"""把 nfmd-check 的**整个应用**挂到 ``/nfmd`` 前缀下(#453 嵌入样机,一次性,不合入)。

以「并库纵向样机」#434 的挂载补丁为底,三处不同:

1. **整个应用挂载**,不是给一组路由造路由组:``host.mount("/nfmd", 门)``,门里面就是
   nfmd-check 自己的 ``create_app(...)``(150 条路由、5 个页面、静态资源全在里面)。
   页面 ``/nfmd/…``、静态资源 ``/nfmd/static/…``、接口 ``/nfmd/api/…``。
2. **挂载处放操作人与角色档判定**::class:`NfmdIdentityGate` 认网站的登录 cookie、
   查出用户,把身份(用户名、角色、有哪些档)放进请求上下文 ``scope["state"]``,
   nfmd-check 的入口中间件据此要求「有身份且有档」并按对照表强制写接口的档;
   同时把用户名放进 :data:`~nfm_db.nfmd_bridge.session_db.OPERATOR`,直连适配器
   每次取数代报操作人。本仓不自己认证;这里也不拒请求,只放身份(没有就放 None)。
3. **宿主给的两个对号函数**:``site_ref_of``(这篇在网站里的页面地址,给跳转通道)、
   ``pdf_source_of``(PDF 原件,网站端只来自网站文献库);外加一条宿主自己的
   「能不能进这一篇」判断接口 ``GET /api/v1/nfmd/access``。

样机开关(环境变量,只为本机量读数用):

- ``NFMD453_MOUNT=1`` 才挂(缺省不挂:宿主自己的启动与测试不受影响;量「挂载前后的
  差别」就是开关它)。
- ``NFMD453_*_DIR``:本仓要的几个目录(见 :func:`_mount_settings`)。
- ``NFMD453_DENY``:逗号分隔的 slug 清单,模拟「这一篇存在但这个账号没权限」。
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.concurrency import run_in_threadpool
from starlette.requests import Request as StarletteRequest
from starlette.routing import Mount
from starlette.types import ASGIApp, Receive, Scope, Send

from nfm_db.api.v1.auth import get_current_active_user, get_current_user
from nfm_db.database import get_db
from nfm_db.models.user import User
from nfm_db.nfmd_bridge import make_session_db
from nfm_db.nfmd_bridge.session_db import OPERATOR
from nfm_db.schemas.common import ApiResponse

#: 嵌入前缀(ADR-026 D6 修订的「嵌入前缀清单」,当前只有这一条)
MOUNT_PREFIX = "/nfmd"
#: 并入表在网站库里的 schema(真实落位由「并入表落位」票定;样机只求不与宿主同名表相撞)
SCHEMA = "nfmd"
COOKIE_NAME = "access_token"
_TAGS = ["nfmd-check(#453 样机)"]
_SCRATCH = Path("/Users/lwj04/Projects/nfmd-check-wt-453/.scratch/453")


@dataclass(frozen=True)
class MountSettings:
    source_dir: str      # 本仓「全文目录」文件轨——网站端恒数据库模式,给个空目录即可
    out_dir: str         # 本仓的输出根(文件轨存档用;数据库模式下基本不写)
    storage_root: str    # 本仓文件存储(本地盘实现)的根目录
    library_dir: str     # 网站文献库的 PDF 原件在样机里放的目录(<slug>.pdf)


def _mount_settings() -> MountSettings:
    return MountSettings(
        source_dir=os.environ.get("NFMD453_SOURCE_DIR", str(_SCRATCH / "nfmd-src")),
        out_dir=os.environ.get("NFMD453_OUT_DIR", str(_SCRATCH / "nfmd-out")),
        storage_root=os.environ.get("NFMD453_STORAGE_ROOT", str(_SCRATCH / "nfmd-storage")),
        library_dir=os.environ.get("NFMD453_LIBRARY_DIR", str(_SCRATCH / "library")),
    )


# ---------------------------------------------------------------------------
# 宿主给的对号函数
# ---------------------------------------------------------------------------

def _norm_doi(value: str | None) -> str:
    return (value or "").strip().removeprefix("https://doi.org/").removeprefix("http://dx.doi.org/").lower()


def _norm_title(value: str | None) -> str:
    return (value or "").removesuffix(".pdf").strip().lower()


def _same_paper(paper: dict, source: dict) -> bool:
    """样机的对号规则只有两条:DOI 相同,或标题(去掉 .pdf)相同。"""
    doi_a, doi_b = _norm_doi(paper.get("doi")), _norm_doi(source.get("doi"))
    if doi_a and doi_a == doi_b:
        return True
    title_a, title_b = _norm_title(paper.get("title")), _norm_title(source.get("title"))
    return bool(title_a) and title_a == title_b


class _SiteRef:
    """nfmd-check 的文献 → 网站文献详情页地址。

    真实落位与对号键由「并入表落位」「记录落点」等票定,这里只演示「宿主给一个函数、
    本仓不自己猜」。结果缓存半分钟:/api/slugs 一次要问全部论文。
    """

    def __init__(self, nfmd_db, host_db) -> None:
        self.nfmd_db, self.host_db = nfmd_db, host_db
        self._cache: dict[str, str | None] = {}
        self._stamp = 0.0

    def _refresh(self) -> None:
        import time

        if self._cache and time.time() - self._stamp < 30:
            return
        sources = self.host_db.select("data_sources", order="title")
        self._cache = {}
        for p in self.nfmd_db.select("papers", order="slug"):
            hit = next((s for s in sources if _same_paper(p, s)), None)
            self._cache[p["slug"]] = f"/publications/{hit['id']}" if hit else None
        self._stamp = time.time()

    def __call__(self, slug: str) -> str | None:
        self._refresh()
        return self._cache.get(slug)


def _pdf_source_of(library_dir: str):
    """宿主的 PDF 原件来源(样机:网站文献库目录下的 <slug>.pdf → 本地文件路径)。

    返回的是路径而不是字节:本仓用 FileResponse 送出,带 Range 支持(pdf.js 分段取)。
    """

    def _path(slug: str) -> str | None:
        root = Path(library_dir).resolve()
        target = (root / f"{slug}.pdf").resolve()
        if root not in target.parents or not target.is_file():
            return None
        return str(target)

    return _path


# ---------------------------------------------------------------------------
# 挂载处的门:认 cookie → 放身份与操作人
# ---------------------------------------------------------------------------

#: nfmd-check 约定的身份键(与 nfmd_check.annotate.host.IDENTITY_KEY 相同)
IDENTITY_KEY = "nfmd_identity"


class NfmdIdentityGate:
    """挂在宿主应用与 nfmd-check 应用之间的纯 ASGI 一层。

    宿主没法给子应用的路由挂依赖,所以在这里统一做:认网站登录 cookie、查出用户、
    把身份放进 ``scope["state"]``(nfmd-check 从这里读),并把用户名设为当前请求的
    操作人。**这一层不拒请求**——拒绝是 nfmd-check 入口中间件的事(401/403 的
    文案与形状都由它定,宿主的全局异常处理器碰不到)。

    认用户直接复用宿主自己的登录依赖 :func:`get_current_user`(先 cookie、再
    Authorization 头;查用户表;令牌无效或用户不在都抛 401)——挂载处不另写一套认证。
    """

    def __init__(self, app: ASGIApp, tier_decider=None) -> None:
        from nfmd_check.annotate import roles

        self.app = app
        #: 角色档判定(宿主注入;缺省用 nfmd-check 出的换算表)
        self.tier_decider = tier_decider or roles.tiers_for

    async def resolve(self, scope: Scope):
        from fastapi import HTTPException
        from nfmd_check.annotate.host import HostIdentity

        request = StarletteRequest(scope)
        if not request.cookies.get(COOKIE_NAME):
            return None          # 嵌入面只认 cookie(本仓不传令牌)
        agen = get_db()
        try:
            db = await agen.__anext__()
            try:
                user = await get_current_user(request, None, db)
            finally:
                await agen.aclose()
        except (HTTPException, StopAsyncIteration, RuntimeError):
            return None
        if not user.is_active:
            return None
        # 服务账号没有角色(网站端不放行:身份在、档位空 ⇒ nfmd-check 回 403)
        role = None if user.is_service_account else (
            user.blog_role.value if user.blog_role else None)
        return HostIdentity(username=user.username, role=role, user_id=str(user.id),
                            tiers=frozenset(self.tier_decider(role)))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        identity = await self.resolve(scope)
        scope.setdefault("state", {})[IDENTITY_KEY] = identity
        token = OPERATOR.set(identity.username if identity is not None else None)
        try:
            await self.app(scope, receive, send)
        finally:
            OPERATOR.reset(token)     # 同一条连接上的下一个请求不继承


# ---------------------------------------------------------------------------
# 装配
# ---------------------------------------------------------------------------

def build_nfmd_app():
    """装配 nfmd-check 应用:直连适配器(桥自建连接池)+宿主配置+对号函数。"""
    from nfmd_check.annotate import host_diff
    from nfmd_check.annotate.app import create_app
    from nfmd_check.annotate.host import HostConfig

    cfg = _mount_settings()
    for d in (cfg.source_dir, cfg.out_dir, cfg.storage_root, cfg.library_dir):
        Path(d).mkdir(parents=True, exist_ok=True)
    db = make_session_db(schema=SCHEMA, mode="loop", storage_root=cfg.storage_root)
    host_db = make_session_db(schema="public", mode="loop")   # 同一座桥,读宿主自己的表做对号
    site_ref = _SiteRef(db, host_db)
    host = HostConfig(
        prefix=MOUNT_PREFIX, embedded=True,
        refresh_url="/api/v1/auth/refresh",       # 401 先调它重试一次(本仓请求封装)
        login_url="/login?redirect=/annotate",    # 不在外壳页里单独打开时的去处
        host_diff=host_diff.website_defaults(),   # 宿主差异开关(由宿主决定开哪些)
    )
    return create_app(
        source_dir=cfg.source_dir, out_dir=cfg.out_dir, db=db, host=host,
        site_ref_of=site_ref, pdf_source_of=_pdf_source_of(cfg.library_dir))


def build_access_router():
    """「能不能进这一篇」判断接口(外壳页先判后装、文献详情页入口显隐都问它)。"""
    router = APIRouter(prefix="/nfmd", tags=_TAGS)

    @router.get("/access")
    async def nfmd_access(
            user: User = Depends(get_current_active_user),
            paper: str | None = None, literature: str | None = None):
        from nfmd_check.annotate import roles

        def _body(**data):
            return ApiResponse(success=True, data=data)   # 与宿主其它接口同一个信封

        role = None if user.is_service_account else (
            user.blog_role.value if user.blog_role else None)
        if not roles.tiers_for(role):
            return _body(can_enter=False, reason="no_role", paper=paper, role=role)
        settings = _mount_settings()
        nfmd_db = make_session_db(schema=SCHEMA, mode="loop", storage_root=settings.storage_root)
        host_db = make_session_db(schema="public", mode="loop")
        denied = {s.strip() for s in os.environ.get("NFMD453_DENY", "").split(",") if s.strip()}
        site_ref = _SiteRef(nfmd_db, host_db)

        if literature:
            row = await run_in_threadpool(host_db.select_one, "data_sources", {"id": literature})
            if row is None:
                return _body(can_enter=False, reason="not_found", literature=literature, role=role)
            slug = await run_in_threadpool(_slug_of_literature, nfmd_db, row)
            if slug is None:
                return _body(can_enter=False, reason="not_linked", literature=literature, role=role)
            paper = slug
        if not paper:
            # 没指定篇:只做角色判断;进了标注器由它自己的论文下拉切篇
            # (按篇的准入不在本样机范围——本仓接口自己不认「这一篇谁能看」)
            return _body(can_enter=True, reason="ok", paper=None, site_ref=None, role=role)
        if paper in denied:
            # 样机里用环境变量模拟「这一篇存在但这个账号没权限」;真实判断归 #452 的规则
            return _body(can_enter=False, reason="denied", paper=paper, role=role)
        row = await run_in_threadpool(nfmd_db.select_one, "papers", {"slug": paper})
        if row is None:
            return _body(can_enter=False, reason="not_found", paper=paper, role=role)
        return _body(can_enter=True, reason="ok", paper=paper, role=role,
                     site_ref=await run_in_threadpool(site_ref, paper))

    return router


def _slug_of_literature(nfmd_db, row: dict) -> str | None:
    for p in nfmd_db.select("papers", order="slug"):
        if _same_paper(p, row):
            return p["slug"]
    return None


class _LazyNfmdApp:
    """首次请求才装配 nfmd-check 应用。

    装配要读本仓的已存设置(库里的 app_settings),所以不放在宿主的启动/导入路径上:
    宿主起来时不连库,第一个打到 ``/nfmd`` 的请求才装配(只装配一次)。
    """

    def __init__(self) -> None:
        self._app = None
        self._lock = threading.Lock()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self._app is None:
            self._app = await run_in_threadpool(self._build)
        await self._app(scope, receive, send)

    def _build(self):
        with self._lock:
            if self._app is None:
                self._app = build_nfmd_app()
        return self._app


class _RootTolerantMount(Mount):
    """挂载点,另外认「正好等于前缀」的路径(不带尾斜杠),补上尾斜杠再往下传。

    实测的坑:Starlette 挂载点的匹配式是 ``^/nfmd/(?P<path>.*)$``,``/nfmd`` 进不来,
    宿主路由层会回「跳到 /nfmd/」(307);而网站前端又会把 ``/nfmd/`` 归一成 ``/nfmd``
    (308)。那个 307 的 Location 是后端自己的地址(``http://127.0.0.1:端口/nfmd/``,
    生产上是容器内部主机名),浏览器到不了;要不是绝对地址,就与 308 首尾相接成无限循环。
    """

    def matches(self, scope: Scope):
        if (scope.get("type") == "http" and scope.get("path") == self.path
                and not scope.get("root_path")):
            scope["path"] = self.path + "/"
            if scope.get("raw_path") is not None:
                scope["raw_path"] = scope["raw_path"] + b"/"
        return super().matches(scope)


def mount_nfmd(host_app: FastAPI, *, prefix: str = MOUNT_PREFIX,
               tier_decider=None) -> bool:
    """把 nfmd-check 整个应用挂进宿主应用(挂在路由清单之后,不动既有路由的匹配次序)。

    返回是否挂了。宿主工厂只在「整套装配」时调这里——分簇测试传路由子集时不挂。
    """
    if os.environ.get("NFMD453_MOUNT", "") != "1":
        return False
    host_app.include_router(build_access_router(), prefix="/api/v1")
    host_app.router.routes.append(_RootTolerantMount(
        prefix, NfmdIdentityGate(_LazyNfmdApp(), tier_decider)))
    return True
