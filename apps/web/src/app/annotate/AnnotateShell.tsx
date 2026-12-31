"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import {
  embedFramePath,
  isEmbedMessage,
  roleLabel,
  shellPath,
  toEmbedState,
  toNavigateTarget,
  type EmbedState,
  type EmbedView,
} from "./embedProtocol"

/**
 * 「能不能进这一篇」判断接口的回答（后端 GET /api/v1/nfmd/access 的 data）。
 */
interface AccessDecision {
  readonly can_enter: boolean
  readonly reason: "ok" | "no_role" | "not_found" | "not_linked" | "denied" | "error"
  readonly paper: string | null
  readonly site_ref?: string | null
  readonly role?: string | null
}

interface Me {
  readonly username?: string
  readonly blog_role?: string | null
}

type Phase =
  | { readonly kind: "checking" }
  | {
      readonly kind: "denied"
      readonly username: string
      readonly access: AccessDecision
      readonly note: string
    }
  | { readonly kind: "ready"; readonly username: string; readonly role: string | null }

const REASON_TEXT: Record<AccessDecision["reason"], { readonly title: string; readonly body: string }> =
  {
    ok: { title: "", body: "" },
    no_role: {
      title: "当前账号不能进入标注与校对",
      body: "需要编辑、审稿人、领域专家或管理员角色。要开通请联系网站管理员。",
    },
    not_found: {
      title: "没有找到这篇文献",
      body: "标注库里没有这一篇。可能地址里的标识不对，或者它还没有入库。",
    },
    not_linked: {
      title: "这篇网站文献还没有标注档案",
      body: "标注库里还没有与它对应的论文记录（按 DOI 或标题对号）。要先在标注库里入库。",
    },
    denied: {
      title: "这篇文献不对当前账号开放",
      body: "它存在，但这个账号不能看。要开通请联系网站管理员。",
    },
    error: {
      title: "暂时无法判断能否进入",
      body: "判断接口出了问题，请稍后再试。",
    },
  }

async function readData<T>(res: Response): Promise<T | null> {
  try {
    const body = (await res.json()) as { data?: T }
    return body && typeof body === "object" && body.data ? body.data : null
  } catch {
    return null
  }
}

/**
 * 标注与校对的外壳页（#453 嵌入样机，一次性补丁）。
 *
 * 页面 = 网站顶栏（根布局自带）＋一条样机提示＋同源 iframe 装 nfmd-check 整个应用。
 *
 * 「先判后装」：先确认登录，再问后端「这个账号能不能进这一篇」，都过了才给 iframe
 * 地址——没登录时不向 /nfmd 发任何请求（本仓的入口中间件也会拦，这里是第一道）。
 * 这一层不改本仓应用的内容，只管三件事：地址（外壳页地址同步「现在在哪」）、
 * 会话失效（收到消息就去登录页，登录后回到这里）、跳转（本仓页面不开新标签，
 * 要去的地方都交给外壳页）。
 */
export function AnnotateShell() {
  const router = useRouter()
  const [phase, setPhase] = useState<Phase>({ kind: "checking" })
  const [frameSrc, setFrameSrc] = useState("")
  const [siteRef, setSiteRef] = useState<string | null>(null)
  const [height, setHeight] = useState(640)
  const wrapRef = useRef<HTMLDivElement>(null)
  const frameRef = useRef<HTMLIFrameElement>(null)
  const paperRef = useRef("")

  const toLogin = useCallback(() => {
    const here = window.location.pathname + window.location.search
    router.replace(`/login?redirect=${encodeURIComponent(here)}`)
  }, [router])

  // ---- 先判后装 --------------------------------------------------------
  useEffect(() => {
    let alive = true
    const decide = async () => {
      const sp = new URLSearchParams(window.location.search)
      const me = await fetch("/api/v1/auth/me", { credentials: "include", cache: "no-store" })
      if (!alive) return
      if (!me.ok) {
        toLogin()
        return
      }
      const user = (await readData<Me>(me)) ?? {}
      if (!alive) return
      const q = new URLSearchParams()
      const paper = sp.get("paper") ?? ""
      const literature = sp.get("literature") ?? ""
      if (paper) q.set("paper", paper)
      else if (literature) q.set("literature", literature)
      const res = await fetch(`/api/v1/nfmd/access${q.toString() ? `?${q}` : ""}`, {
        credentials: "include",
        cache: "no-store",
      })
      if (!alive) return
      const username = user.username ?? ""
      const role = user.blog_role ?? null
      if (!res.ok) {
        setPhase({
          kind: "denied",
          username,
          access: { can_enter: false, reason: "error", paper: paper || null },
          note: `判断接口返回 HTTP ${res.status}。`,
        })
        return
      }
      const access = await readData<AccessDecision>(res)
      if (!alive) return
      if (!access || !access.can_enter) {
        setPhase({
          kind: "denied",
          username,
          access: access ?? {
            can_enter: false,
            reason: "error",
            paper: paper || null,
          },
          note: access ? "" : "判断接口的回答读不懂。",
        })
        return
      }
      // 「网站文献 → 标注库论文」的对号在后端做；地址上给的是文献 id 时以对号结果为准
      paperRef.current = access.paper || paper
      setSiteRef(access.site_ref ?? null)
      setFrameSrc(embedFramePath(shellView(sp), paperRef.current))
      setPhase({ kind: "ready", username, role })
    }
    decide().catch(() => {
      if (alive) {
        setPhase({
          kind: "denied",
          username: "",
          access: { can_enter: false, reason: "error", paper: null },
          note: "网络错误。",
        })
      }
    })
    return () => {
      alive = false
    }
  }, [toLogin])

  // ---- 让框填满 <main> 剩下的高度（根布局：body 一屏、main 自己滚动）--------
  useEffect(() => {
    const update = () => {
      const wrap = wrapRef.current
      const main = wrap?.closest("main")
      if (!wrap || !main) return
      const bottom = main.getBoundingClientRect().top + main.clientHeight
      setHeight(Math.max(320, bottom - wrap.getBoundingClientRect().top))
    }
    update()
    window.addEventListener("resize", update)
    return () => window.removeEventListener("resize", update)
  }, [phase.kind])

  // ---- 页面消息通道 ------------------------------------------------------
  useEffect(() => {
    if (phase.kind !== "ready") return
    const onMessage = (ev: MessageEvent) => {
      if (!isEmbedMessage(ev, frameRef.current?.contentWindow, window.location.origin)) return
      const d = ev.data as { type: string; state?: unknown; to?: unknown }
      if (d.type === "state") {
        const state: EmbedState = toEmbedState(d.state)
        if (state.paper) paperRef.current = state.paper
        const next = shellPath(state)
        if (next !== window.location.pathname + window.location.search) {
          window.history.replaceState(window.history.state, "", next)
        }
        return
      }
      if (d.type === "session-expired") {
        toLogin()
        return
      }
      if (d.type === "navigate") {
        const to = toNavigateTarget(d.to)
        if (!to) return
        if (to.kind === "view") {
          if (to.slug) paperRef.current = to.slug
          setFrameSrc(embedFramePath(to.view, paperRef.current))
          return
        }
        // 地址：站内的在外壳页顶层打开；站外的（样机里不该出现）不开
        const target = new URL(to.url, window.location.origin)
        if (target.origin === window.location.origin) {
          router.push(target.pathname + target.search + target.hash)
        }
      }
    }
    window.addEventListener("message", onMessage)
    return () => window.removeEventListener("message", onMessage)
  }, [phase.kind, router, toLogin])

  if (phase.kind === "checking") {
    return (
      <div className="flex items-center justify-center min-h-[60vh]" role="status" aria-live="polite">
        <div className="text-gray-400 text-sm animate-pulse">正在确认登录与权限…</div>
      </div>
    )
  }

  if (phase.kind === "denied") {
    const text = REASON_TEXT[phase.access.reason]
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <div className="rounded-2xl border border-gray-700 bg-gray-800/60 p-8">
          <h1 className="text-lg font-semibold text-white">{text.title}</h1>
          <p className="mt-3 text-sm leading-7 text-gray-300">
            {text.body}
            {phase.note && <span className="text-gray-500"> {phase.note}</span>}
          </p>
          <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs text-gray-400">
            <dt>当前账号</dt>
            <dd>
              {phase.username || "（未取到）"}
              {phase.access.role ? ` · ${roleLabel(phase.access.role)}` : ""}
            </dd>
            {phase.access.paper && (
              <>
                <dt>文献标识</dt>
                <dd className="break-all">{phase.access.paper}</dd>
              </>
            )}
          </dl>
          <div className="mt-8 flex gap-3 text-sm">
            <Link href="/publications" className="text-blue-400 hover:text-blue-300">
              返回文献列表
            </Link>
            <Link href="/" className="text-gray-400 hover:text-white">
              回网站首页
            </Link>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div ref={wrapRef} className="flex w-full flex-col" style={{ height }}>
      <div className="flex flex-none flex-wrap items-center gap-x-3 gap-y-1 border-b border-amber-700/60 bg-amber-950/40 px-4 py-2 text-xs text-amber-200">
        <span className="font-medium">标注与校对</span>
        <span>嵌入样机：这里看到的和做的改动都只进一次性测试库，不影响正式数据。</span>
        <span className="ml-auto flex items-center gap-3">
          <span data-testid="annotate-shell-user">
            {phase.username} · {roleLabel(phase.role)}
          </span>
          {siteRef && (
            <a href={siteRef} className="underline decoration-dotted hover:text-amber-100">
              网站文献页 ↗
            </a>
          )}
        </span>
      </div>
      <iframe
        ref={frameRef}
        src={frameSrc}
        title="文献标注与校对"
        className="w-full flex-1 min-h-0 border-0"
        allow="fullscreen"
      />
    </div>
  )
}

/** 外壳页地址上的 view 参数（只认三个视图，其余当标注器）。 */
function shellView(sp: URLSearchParams): EmbedView {
  const view = sp.get("view")
  return view === "vocab" || view === "pdf-raw" ? view : "annotator"
}
