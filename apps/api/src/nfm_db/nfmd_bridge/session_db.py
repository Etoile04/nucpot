"""直连适配器(#434 样机,一次性):与 ``nfmd_check.db.SupabaseDb`` 同一套方法,底下走 nucpot 的会话 seam。

放宿主一侧:本仓现行条款是「零 SQL 驱动」(守卫 R3 会拦 sqlalchemy 导入),样机因此让
nfmd-check 代码一行不改,由宿主把适配器从 ``ctx.db`` 注入进去。

三个设计点:

- **行形态交给数据库。** 查询是 ``select to_json(行)``——PostgREST 自己也是让 PostgreSQL
  把行转成 JSON,两边同一套渲染规则(时间戳写法、数字精度、字节串的十六进制写法都由库
  决定),不用手写逐类型转换;键的次序也照列的次序(不用 ``to_jsonb``:它会按键长重排,
  导出表头一类依赖键序的地方会跟着变)。会话上把时区钉成 UTC(PostgREST 的连接固定 UTC)。
  ``render="native"`` 是对账用的对照:不加这一层,直接看原生值差在哪。
- **过滤值照 PostgREST 的做法。** 先当文本,再显式转成列的类型。调用点传什么都是
  ``str(v)``,由列的类型负责解释——与 PostgREST 的 ``列=eq.值`` 等价。
- **表名限定 schema。** 调用点写的都是裸表名,而并入后两边有 4 张同名的表。适配器统一
  加 schema 前缀,不去动 ``search_path``(那会让宿主自己的裸表名解析跟着变)。

SQL 全部用 SQLAlchemy 的表达式构造拼:表、列、类型从库目录反射,每表一次后缓存;
标识符由它负责加引号,值全是绑定参数。本模块里写死的 SQL 只有一条查系统目录的语句
(参数也是绑定的);钉时区用的是库函数 ``set_config``。

#453 嵌入样机在 #434 的基础上补了两样(都在本文件末尾与 ``_pin``):

- **操作人**:每次取数在事务开头 ``set_config('nfmd.operator', …, true)``——「数据访问
  路线怎么并」#425 定的落点(在线请求报登录用户,调用点不改)。操作人由宿主在挂载处
  放进 :data:`OPERATOR`(一个上下文变量),适配器在**调用方线程**里读出来再带过桥。
- **文件存储**:四个 Storage 方法落在一块本地盘上(#425:开发阶段本地盘、部署阶段
  云端对象存储,同一接口按配置切换)。部署阶段把这几个方法换成对象存储实现即可。

没做的(不在样机范围):RPC(3 处调用点,全在本体图)。
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

# nfmd_check 装有(部署期宿主依赖)时用它的定义;CI 未装时用本地等价物——
# 两处值必须一致:IS_NULL=object() 哨兵、DbError=RuntimeError 子类(nfmd_check.db)。
try:
    from nfmd_check.db import IS_NULL, DbError
except ImportError:  # pragma: no cover - CI 不装 nfmd_check
    IS_NULL = object()

    class DbError(RuntimeError):
        """数据库访问失败(网络/HTTP/约束冲突)。"""
from sqlalchemy import (
    ARRAY,
    Text,
    cast,
    column,
    delete,
    func,
    insert,
    literal,
    null,
    select,
    table,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, NoSuchTableError, SQLAlchemyError
from sqlalchemy.sql import text
from sqlalchemy.types import NullType, UserDefinedType

from .loop import LoopBridge

#: 当前请求的操作人。宿主在挂载处 ``set``(请求结束要 ``reset``,否则同一条连接上的
#: 下一个请求会继承);适配器每次取数把它报给库。None=没人报(启动自检一类)。
OPERATOR = contextvars.ContextVar("nfmd_operator", default=None)

#: 本仓用到的三个桶;别的桶名一律拒
_BUCKETS = ("papers", "assets", "datasets")

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ORDER_ITEM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\.(asc|desc))?$")

# PostgREST 把唯一键与外键冲突翻成 HTTP 409,其余(含检查约束 23514)翻成 400。DbError
# 的文本形态("DB <方法> HTTP <码>: {响应体}")照 SupabaseDb 的样子拼,调用点按文本分支的地方不用改。
_CONFLICT = {"23503", "23505"}

# 反射认不出的列类型(如 extensions.ltree)要从系统目录取它带 schema 前缀的类型名。
_TYPE_NAMES_SQL = """
select a.attname, quote_ident(tn.nspname) || '.' || quote_ident(ty.typname)
from pg_attribute a
join pg_class c on c.oid = a.attrelid
join pg_namespace cn on cn.oid = c.relnamespace
join pg_type ty on ty.oid = a.atttypid
join pg_namespace tn on tn.oid = ty.typnamespace
where cn.nspname = :s and c.relname = :t and a.attnum > 0 and not a.attisdropped
order by a.attnum
"""


class _CatalogType(UserDefinedType):
    """反射认不出的列类型:把系统目录里的类型名原样交给 SQLAlchemy 去渲染。"""

    cache_ok = True

    def __init__(self, name: str) -> None:
        self.name = name

    def get_col_spec(self, **kw: Any) -> str:
        return self.name


class MissingTableError(Exception):
    """表不在。带着带 schema 的表名往上抛,由翻译层照 PostgREST 的措辞拼 DbError。"""

    def __init__(self, qualified: str) -> None:
        super().__init__(qualified)
        self.qualified = qualified


def _pg_array_literal(values: list) -> str:
    """Python 列表 → PostgreSQL 数组字面量(文本数组元素的双引号与反斜杠要转义)。"""
    quoted = []
    for v in values:
        s = "NULL" if v is None else '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'
        quoted.append(s)
    return "{" + ",".join(quoted) + "}"


def _is_array(col_type: Any) -> bool:
    return isinstance(col_type, ARRAY) or (
        isinstance(col_type, _CatalogType) and col_type.name.rsplit(".", 1)[-1].startswith("_"))


def _as_text(value: Any, col_type: Any) -> str:
    """调用点给的值 → 文本(与 SupabaseDb 把行 ``json.dumps`` 后交给 PostgREST 解释等价)。"""
    if isinstance(value, (dict, list)):
        # 数组列要 PostgreSQL 数组字面量;jsonb / json 列直接给 JSON 文本
        if _is_array(col_type) and isinstance(value, list):
            return _pg_array_literal(value)
        return json.dumps(value, ensure_ascii=False, default=str)
    return value if isinstance(value, str) else str(value)


def _typed(value: Any, col) -> Any:
    """绑定一个文本参数并转成列的类型。两道 cast:先把参数钉成 text(否则库会按目标类型
    去猜参数的类型),再转成列的类型——这与 PostgREST 的 ``列 = '值'::类型`` 是同一条路。"""
    return cast(cast(literal(_as_text(value, col.type), Text()), Text()), col.type)


async def _rows(session, stmt) -> list[Any]:
    """跑一条单列查询,收全部行。驱动把 ``json`` 类型的值给成文本,这里再解析成对象。"""
    out: list[Any] = []
    for value in (await session.scalars(stmt)).all():
        out.append(json.loads(value) if isinstance(value, str) else value)
    return out


class SessionDb:
    """与 ``SupabaseDb`` 同接口的直连实现。方法都是同步的,内部经桥转到 seam 的异步会话。

    ``mode`` 是 seam 的三种接法(样机要量的就是这三种的差别):

    - ``task``:现成通道——每次调用要一个任务专用工厂(全新的 NullPool engine,用完即弃)。
    - ``loop``:桥循环上建一个长期 engine,只给桥循环用。⚠ 这是 seam 明令禁止的
      「调用点自建 engine」,样机这么做只为量数:seam 现有三条通道没有一条适合
      「别的线程上的同步调用方」。
    - ``shared``:与宿主的请求处理共用默认工厂(危险接法,只为实测跨循环会发生什么)。
    """

    def __init__(self, *, schema: str = "nfmd", mode: str = "task", timeout: float = 30.0,
                 render: str = "pg", bridge: LoopBridge | None = None,
                 storage_root: str | None = None) -> None:
        if not _IDENT.match(schema):
            raise ValueError(f"schema 名不合法: {schema!r}")
        if mode not in ("task", "loop", "shared"):
            raise ValueError(f"未知接法: {mode!r}")
        if render not in ("pg", "native"):
            raise ValueError(f"未知行形态: {render!r}")
        self.schema = schema
        self.mode = mode
        self.timeout = timeout
        self.render = render
        self.bridge = bridge or LoopBridge()
        #: 本地盘文件存储的根目录;None=没配(Storage 方法一调就报)
        self.storage_root = Path(storage_root).resolve() if storage_root else None
        self._tables: dict[str, Any] = {}
        self._loop_factory: Any = None
        self.calls = 0
        #: 读数用:库操作实际发生的线程与事件循环(应是桥线程、桥循环)。
        self.seen_in: dict[str, Any] = {}

    # ------------------------------------------------------------ seam 接法

    def _loop_bound_factory(self) -> Any:
        if self._loop_factory is None:
            from sqlalchemy.ext.asyncio import (
                AsyncSession,
                async_sessionmaker,
                create_async_engine,
            )

            from nfm_db.config import get_settings

            engine = create_async_engine(get_settings().database_url, echo=False)
            self._loop_factory = async_sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False)
        return self._loop_factory

    @asynccontextmanager
    async def _session(self, operator: str | None):
        from nfm_db import database as seam

        if self.mode == "task":
            async with seam.task_session_factory() as factory:
                async with factory() as session, session.begin():
                    await self._pin(session, operator)
                    yield session
        elif self.mode == "loop":
            async with self._loop_bound_factory()() as session, session.begin():
                await self._pin(session, operator)
                yield session
        else:
            async with seam.get_session_factory()() as session, session.begin():
                await self._pin(session, operator)
                yield session

    @classmethod
    async def _pin(cls, session, operator: str | None) -> None:
        # set_config(…, true) 等价于 SET LOCAL,只管本事务;它返回一行,所以能走 scalars
        await session.scalars(select(func.set_config(
            literal("TimeZone"), literal("UTC"), literal(True))))
        # 操作人(#425 的落点):每次取数代报,行级规则以后从这里取当前是谁
        await session.scalars(select(func.set_config(
            literal("nfmd.operator"), literal(operator or ""), literal(True))))

    def _run(self, op: str, work) -> Any:
        self.calls += 1
        operator = OPERATOR.get()      # 在调用方线程里读:请求的上下文不会自己过桥

        async def inner() -> Any:
            self.seen_in["thread_ident"] = threading.get_ident()
            self.seen_in["loop_id"] = id(asyncio.get_running_loop())
            async with self._session(operator) as session:
                return await work(session)

        try:
            return self.bridge.run(inner(), self.timeout)
        except DbError:
            raise
        except (MissingTableError, SQLAlchemyError) as e:
            raise self._translate(op, e) from e

    @staticmethod
    def _pg_error(exc: Exception):
        """顺着异常链找驱动报的那个库错误:链条最深、带 sqlstate 的那个才有完整的消息字段。"""
        found, cur, seen = None, exc, set()
        while cur is not None and id(cur) not in seen:
            seen.add(id(cur))
            if getattr(cur, "sqlstate", None):
                found = cur
            nxt = getattr(cur, "orig", None)
            cur = nxt if nxt is not None else cur.__cause__
        return found

    @classmethod
    def _translate(cls, op: str, exc: Exception) -> DbError:
        if isinstance(exc, MissingTableError):
            return DbError(f'DB {op} HTTP 404: {{"code":"PGRST205","details":null,'
                           f'"hint":null,"message":"Could not find the table '
                           f"'{exc.qualified}' in the schema cache\"}}")
        orig = cls._pg_error(exc)
        state = getattr(orig, "sqlstate", None)
        if isinstance(exc, NoSuchTableError) or state == "42P01":
            return cls._missing(op)
        if state is None:
            if isinstance(exc, DBAPIError):
                # 连不上库一类:SupabaseDb 的同类文案是「DB <方法> 网络失败: <异常类名>」
                return DbError(f"DB {op} 网络失败: {type(orig or exc).__name__}")
            # 语句本身的问题(不是库报的错),PostgREST 那边不会有对应形态,如实报出来
            return DbError(f"DB {op} 失败: {type(exc).__name__}: {str(exc)[:200]}")
        if state in _CONFLICT:
            code = 409
        elif state == "42501" or state.startswith(("42", "62")):
            code = 403
        else:
            code = 400
        body = json.dumps({"code": state, "details": getattr(orig, "detail", None),
                           "hint": getattr(orig, "hint", None),
                           "message": getattr(orig, "message", None)},
                          ensure_ascii=False, separators=(",", ":"))
        return DbError(f"DB {op} HTTP {code}: {body[:300]}")

    @staticmethod
    def _missing(op: str) -> DbError:
        return DbError(f'DB {op} HTTP 404: {{"code":"PGRST205","details":null,'
                       '"hint":null,"message":"Could not find table in the schema cache"}}')

    # ------------------------------------------------------------ 表对象(反射)

    async def _table(self, session, name: str):
        cached = self._tables.get(name)
        if cached is not None:
            return cached
        if not _IDENT.match(name):
            raise DbError(f'DB GET HTTP 400: 表名不合法: {name!r}')
        conn = await session.connection()
        result = await session.stream(
            text(_TYPE_NAMES_SQL).bindparams(s=self.schema, t=name))
        catalog_types = {n: t for n, t in await result.all()}

        def reflect(sync_conn) -> list:
            from sqlalchemy import inspect

            cols = []
            for c in inspect(sync_conn).get_columns(name, schema=self.schema):
                typ = c["type"]
                if isinstance(typ, NullType):
                    typ = _CatalogType(catalog_types.get(c["name"], "text"))
                cols.append(column(c["name"], typ))
            return cols

        try:
            cols = await conn.run_sync(reflect)
        except NoSuchTableError:
            raise MissingTableError(f"{self.schema}.{name}") from None
        tbl = table(name, *cols, schema=self.schema)
        self._tables[name] = tbl
        return tbl

    # ------------------------------------------------------------ 查询部件

    @staticmethod
    def _conditions(tbl, filters: dict | None) -> list:
        conds = []
        for col, value in (filters or {}).items():
            if col not in tbl.c:
                raise DbError(f'DB GET HTTP 400: {{"code":"42703","details":null,"hint":null,'
                              f'"message":"column {tbl.name}.{col} does not exist"}}')
            c = tbl.c[col]
            if value is IS_NULL:
                conds.append(c.is_(None))
            elif value is None:
                continue  # 与 SupabaseDb 同:过滤值为 None 的条件被跳过,不是「IS NULL」
            else:
                conds.append(c == _typed(value, c))
        return conds

    @staticmethod
    def _order_clauses(tbl, order: str | None) -> list:
        out = []
        for part in (order or "").split(","):
            if not part.strip():
                continue
            m = _ORDER_ITEM.match(part.strip())
            if not m or m.group(1) not in tbl.c:
                raise DbError(f"DB GET HTTP 400: order 不合法: {order!r}")
            c = tbl.c[m.group(1)]
            # 不写空值次序:PostgREST 的 asc / desc 与 PostgreSQL 缺省一致
            out.append(c.desc() if m.group(2) == "desc" else c.asc())
        return out

    @staticmethod
    def _values(tbl, row: dict) -> dict:
        exprs = {}
        for col, value in row.items():
            if col not in tbl.c:
                raise DbError(f'DB POST HTTP 400: {{"code":"PGRST204","details":null,"hint":null,'
                              f'"message":"Could not find the \'{col}\' column of '
                              f"'{tbl.name}' in the schema cache\"}}")
            c = tbl.c[col]
            exprs[col] = cast(null(), c.type) if value is None else _typed(value, c)
        return exprs

    @staticmethod
    async def _returning(session, dml) -> list[dict]:
        cte = dml.returning(dml.table).cte("w")
        return list(await _rows(session, select(func.to_json(cte.table_valued())).select_from(cte)))

    @staticmethod
    def _id_clause(tbl, row_id):
        if "id" not in tbl.c:
            raise DbError('DB GET HTTP 400: {"code":"42703","details":null,"hint":null,'
                          '"message":"column id does not exist"}}')
        return tbl.c.id == _typed(row_id, tbl.c.id)

    # ------------------------------------------------------------ 表:读

    def select(self, table: str, filters: dict | None = None, order: str | None = None,
               limit: int | None = None, offset: int | None = None) -> list[dict]:
        async def work(session):
            tbl = await self._table(session, table)
            # 起个别名才能把「整行」交给 to_jsonb(表对象本身不能当函数参数)
            alias = tbl.alias("t")
            stmt = (select(func.to_json(alias.table_valued())).select_from(alias)
                    if self.render == "pg" else select(alias))
            stmt = stmt.where(*self._conditions(alias, filters))
            order_clauses = self._order_clauses(alias, order)
            if order_clauses:
                stmt = stmt.order_by(*order_clauses)
            if limit is not None:
                stmt = stmt.limit(limit)
            if offset:
                stmt = stmt.offset(offset)
            if self.render == "pg":
                return list(await _rows(session, stmt))
            result = await session.stream(stmt)  # 对照:驱动给的原生值
            return [dict(r._mapping) for r in await result.all()]

        return self._run("GET", work)

    def select_one(self, table: str, filters: dict, order: str | None = None) -> dict | None:
        rows = self.select(table, filters, order=order, limit=1)
        return rows[0] if rows else None

    def select_all(self, table: str, filters: dict | None = None, order: str | None = None,
                   page: int = 1000) -> list[dict]:
        if not order:
            raise ValueError("select_all 需要确定性 order(分页稳定性)")
        rows: list[dict] = []
        offset = 0
        while True:
            batch = self.select(table, filters, order=order, limit=page, offset=offset)
            rows.extend(batch)
            if len(batch) < page:
                return rows
            offset += page

    def schema_snapshot(self) -> dict[str, frozenset[str]]:
        """表 → 列名集合。与 PostgREST 的 OpenAPI 根同口径:只列有主键的表。"""
        async def work(session):
            conn = await session.connection()

            def snap(sync_conn) -> dict[str, frozenset[str]]:
                from sqlalchemy import inspect

                insp = inspect(sync_conn)
                out: dict[str, frozenset[str]] = {}
                names = (insp.get_table_names(schema=self.schema)
                         + insp.get_view_names(schema=self.schema))
                for name in names:
                    pk = insp.get_pk_constraint(name, schema=self.schema)
                    if pk.get("constrained_columns"):
                        cols = insp.get_columns(name, schema=self.schema)
                        out[name] = frozenset(c["name"] for c in cols)
                return out

            return await conn.run_sync(snap)

        return self._run("GET", work)

    # ------------------------------------------------------------ 表:写

    def insert(self, table: str, row: dict) -> dict:
        async def work(session):
            tbl = await self._table(session, table)
            got = await self._returning(session, insert(tbl).values(**self._values(tbl, row)))
            return got[0] if got else {}

        return self._run("POST", work)

    def insert_many(self, table: str, rows: list[dict]) -> list[dict]:
        """逐行插入、同一事务;返回全部行(与 PostgREST 的整批返回同形)。"""
        async def work(session):
            tbl = await self._table(session, table)
            out: list[dict] = []
            for row in rows:
                out.extend(await self._returning(
                    session, insert(tbl).values(**self._values(tbl, row))))
            return out

        return self._run("POST", work)

    def upsert(self, table: str, rows: list[dict], on_conflict: str) -> list[dict]:
        keys = [k.strip() for k in on_conflict.split(",")]
        async def work(session):
            tbl = await self._table(session, table)
            out: list[dict] = []
            for row in rows:
                stmt = pg_insert(tbl).values(**self._values(tbl, row))
                sets = {c: stmt.excluded[c] for c in row if c not in keys}
                stmt = stmt.on_conflict_do_update(index_elements=keys, set_=sets)
                out.extend(await self._returning(session, stmt))
            return out

        return self._run("POST", work)

    def update(self, table: str, row_id: str, patch: dict) -> dict:
        async def work(session):
            tbl = await self._table(session, table)
            stmt = update(tbl).where(self._id_clause(tbl, row_id))
            if patch:
                stmt = stmt.values(**self._values(tbl, patch))
            got = await self._returning(session, stmt)
            return got[0] if got else {}

        return self._run("PATCH", work)

    def delete(self, table: str, row_id: str) -> None:
        """按 id 删行(幂等:行不存在同样成功)。"""
        async def work(session):
            tbl = await self._table(session, table)
            # 带一个 returning 只为让语句返回行(取结果的统一走法);返回值不外露
            await session.scalars(
                delete(tbl).where(self._id_clause(tbl, row_id)).returning(tbl.c.id))

        return self._run("DELETE", work)

    def delete_where(self, table: str, filters: dict) -> list[dict]:
        """等值过滤删行,返回被删行(与 SupabaseDb 同契约:空过滤拒绝)。"""
        if not filters:
            raise ValueError("delete_where 需要非空过滤条件(禁止无界删除)")
        async def work(session):
            tbl = await self._table(session, table)
            stmt = delete(tbl).where(*self._conditions(tbl, filters))
            return await self._returning(session, stmt)

        return self._run("DELETE", work)

    # ------------------------------------------------------------ 没做的

    def _not_done(self, *args, **kwargs):
        raise NotImplementedError("样机没做:RPC(本体图祖先、后代、子树三个查询函数)")

    rpc = _not_done

    # ------------------------------------------------------------ 文件:本地盘

    def _object_path(self, bucket: str, path: str) -> Path:
        if self.storage_root is None:
            raise DbError("DB Storage 网络失败: 文件存储根目录没配")
        if bucket not in _BUCKETS:
            raise DbError(f"DB Storage HTTP 400: 未知桶 {bucket!r}")
        root = (self.storage_root / bucket).resolve()
        target = (root / path).resolve()
        # 防目录穿越:解析后的路径必须还在桶目录里
        if root not in target.parents and target != root:
            raise DbError(f"DB Storage HTTP 400: 对象路径不合法 {path!r}")
        return target

    def storage_upload(self, bucket: str, path: str, data: bytes,
                       content_type: str = "application/octet-stream",
                       *, upsert: bool = True) -> None:
        target = self._object_path(bucket, path)
        if not upsert and target.exists():
            # 与 Supabase Storage 拒绝覆盖时的报错同通道(调用点按文本分支)
            raise DbError("DB POST HTTP 409: {\"code\":\"Duplicate\","
                          "\"message\":\"The resource already exists\"}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def storage_download(self, bucket: str, path: str) -> bytes:
        target = self._object_path(bucket, path)
        if not target.is_file():
            # 与真栈缺对象的报错同形(storage v1.74 实测:HTTP 404 或 400 + NoSuchKey)
            raise DbError('DB GET HTTP 404: {"code":"NoSuchKey","message":"Object not found"}')
        return target.read_bytes()

    def storage_delete(self, bucket: str, path: str) -> None:
        """幂等:不存在同样成功(与 SupabaseDb 同口径)。"""
        target = self._object_path(bucket, path)
        if target.is_file():
            target.unlink()

    def storage_list(self, bucket: str, prefix: str = "") -> list[str]:
        root = self._object_path(bucket, "_")
        if not root.parent.exists():
            return []
        base = root.parent
        return sorted(str(p.relative_to(base)) for p in base.rglob("*")
                      if p.is_file() and str(p.relative_to(base)).startswith(prefix))
