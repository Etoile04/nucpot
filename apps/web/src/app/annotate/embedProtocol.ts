/**
 * 标注外壳页 ↔ nfmd-check 嵌入页之间的约定（#453 嵌入样机，一次性补丁）。
 *
 * 本文件只有纯函数，便于单测。协议的另一半在本仓 nfmd-check 的
 * nfmd_check/annotate/static/host-bridge.js；两边都只认同源消息，并且用
 * `ev.source` 核对「就是装我的那一层窗口」。
 *
 * 页面间消息（window.postMessage，targetOrigin 写死本源）：
 *   本仓页 → 外壳页  {v: 1, source: "nfmd-embed", type: "state", state}
 *                  {v: 1, source: "nfmd-embed", type: "navigate", to}
 *                  {v: 1, source: "nfmd-embed", type: "session-expired", reason}
 *   外壳页 → 本仓页  {v: 1, source: "nfmd-shell", type: …}（样机里暂未用到）
 */

/** 消息协议版本号；与本仓 host.py 的 PROTOCOL_VERSION 相同 */
export const PROTOCOL_VERSION = 1

/** nfmd-check 整个应用在网站里的挂载前缀（与 next.config.ts 的转发规则、后端的挂载点一致） */
export const EMBED_PREFIX = "/nfmd"

/** 外壳页自己的路由 */
export const SHELL_PATH = "/annotate"

/** 本仓页面上报的「现在在哪」 */
export interface EmbedState {
  readonly paper?: string
  readonly tab?: string
  readonly record?: string
  readonly page?: number
  readonly view?: string
}

export type EmbedView = "annotator" | "vocab" | "pdf-raw"

const VIEWS: readonly EmbedView[] = ["annotator", "vocab", "pdf-raw"]

function asView(value: unknown): EmbedView {
  return VIEWS.includes(value as EmbedView) ? (value as EmbedView) : "annotator"
}

function asText(value: unknown): string {
  return typeof value === "string" ? value : ""
}

/** 外壳页地址 ↔ 参数：外壳页地址就是「现在在哪」的可分享形式。 */
export function shellPath(state: EmbedState): string {
  const sp = new URLSearchParams()
  if (state.paper) sp.set("paper", state.paper)
  if (state.tab && state.tab !== "chain") sp.set("tab", state.tab)
  if (state.record) sp.set("rec", state.record)
  if (state.page) sp.set("page", String(state.page))
  const view = asView(state.view)
  if (view !== "annotator") sp.set("view", view)
  const q = sp.toString()
  return SHELL_PATH + (q ? `?${q}` : "")
}

/**
 * 本仓应用的某个页面在网站里的地址（页面、静态资源、接口都挂在 EMBED_PREFIX 下）。
 *
 * 标注器首页写成不带尾斜杠的 `/nfmd`：Next 会把 `/nfmd/` 归一成 `/nfmd`（308），而
 * 挂载处对 `/nfmd` 直接出首页。写 `/nfmd/` 也能到，只是白多一跳。
 */
export function embedFramePath(view: EmbedView, paper: string): string {
  if (view === "vocab") return `${EMBED_PREFIX}/ontology`
  if (view === "pdf-raw") {
    return paper ? `${EMBED_PREFIX}/pdf-raw/${encodeURIComponent(paper)}` : EMBED_PREFIX
  }
  return EMBED_PREFIX + (paper ? `?slug=${encodeURIComponent(paper)}` : "")
}

/** 外壳页地址上的参数 → 装哪个页面 */
export function shellParamsToFrame(search: string): string {
  const sp = new URLSearchParams(search)
  return embedFramePath(asView(sp.get("view")), asText(sp.get("paper")))
}

/** 外壳页收到一条消息时判断：是不是「我装的那个框」发来的协议消息。 */
export function isEmbedMessage(
  ev: MessageEvent,
  frameWindow: Window | null | undefined,
  origin: string,
): boolean {
  if (ev.origin !== origin) return false
  if (!frameWindow || ev.source !== frameWindow) return false
  const d = ev.data as { v?: unknown; source?: unknown; type?: unknown } | null
  if (!d || typeof d !== "object") return false
  return d.v === PROTOCOL_VERSION && d.source === "nfmd-embed" && typeof d.type === "string"
}

/** 把消息里的 state 收成可信的形状（缺的、类型不对的一律当没有）。 */
export function toEmbedState(raw: unknown): EmbedState {
  if (!raw || typeof raw !== "object") return {}
  const r = raw as Record<string, unknown>
  const out: { paper?: string; tab?: string; record?: string; page?: number; view?: string } = {}
  if (typeof r.paper === "string" && r.paper) out.paper = r.paper
  if (typeof r.tab === "string" && r.tab) out.tab = r.tab
  if (typeof r.record === "string" && r.record) out.record = r.record
  if (typeof r.page === "number" && Number.isFinite(r.page) && r.page > 0) out.page = r.page
  if (typeof r.view === "string" && r.view) out.view = r.view
  return out
}

/** `navigate` 消息的 to：只认两种——换本仓的某个视图、去某个地址。 */
export function toNavigateTarget(raw: unknown):
  | { kind: "view"; view: EmbedView; slug: string }
  | { kind: "url"; url: string }
  | null {
  if (!raw || typeof raw !== "object") return null
  const r = raw as Record<string, unknown>
  if (r.kind === "view") return { kind: "view", view: asView(r.view), slug: asText(r.slug) }
  if (r.kind === "url" && typeof r.url === "string" && r.url) return { kind: "url", url: r.url }
  return null
}

const ROLE_LABELS: Readonly<Record<string, string>> = {
  admin: "管理员",
  editor: "编辑",
  reviewer: "审稿人",
  domain_expert: "领域专家",
}

export function roleLabel(role: string | null | undefined): string {
  if (!role) return "无工作人员角色"
  return ROLE_LABELS[role] ?? role
}
