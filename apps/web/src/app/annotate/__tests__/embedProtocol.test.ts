// @vitest-environment node
/**
 * 标注外壳页 ↔ nfmd-check 嵌入页的约定（#453 嵌入样机）：地址与消息校核的纯函数。
 */

import { describe, expect, it } from "vitest"
import {
  EMBED_PREFIX,
  PROTOCOL_VERSION,
  embedFramePath,
  isEmbedMessage,
  roleLabel,
  shellPath,
  shellParamsToFrame,
  toEmbedState,
  toNavigateTarget,
} from "../embedProtocol"

describe("embedProtocol · 地址", () => {
  it("外壳页地址：缺省状态就是光秃秃的 /annotate", () => {
    expect(shellPath({})).toBe("/annotate")
    expect(shellPath({ tab: "chain", page: 0, view: "annotator" })).toBe("/annotate")
  })

  it("外壳页地址：有值的才写进去，标识里的特殊字符要转义", () => {
    expect(shellPath({ paper: "li-2020-a", tab: "review", record: "r1", page: 7 })).toBe(
      "/annotate?paper=li-2020-a&tab=review&rec=r1&page=7",
    )
    expect(shellPath({ paper: "a b/c" })).toBe("/annotate?paper=a+b%2Fc")
  })

  it("外壳页地址：视图只认三个，不认识的当标注器（不写进地址）", () => {
    expect(shellPath({ view: "vocab" })).toBe("/annotate?view=vocab")
    expect(shellPath({ view: "pdf-raw" })).toBe("/annotate?view=pdf-raw")
    expect(shellPath({ view: "nope" })).toBe("/annotate")
  })

  it("嵌入页地址：三个视图各自的地址都挂在 /nfmd 前缀下；首页不带尾斜杠（Next 会把 /nfmd/ 归一成 /nfmd）", () => {
    expect(embedFramePath("annotator", "li-2020-a")).toBe("/nfmd?slug=li-2020-a")
    expect(embedFramePath("annotator", "")).toBe("/nfmd")
    expect(embedFramePath("vocab", "li-2020-a")).toBe("/nfmd/ontology")
    expect(embedFramePath("pdf-raw", "li 2020")).toBe("/nfmd/pdf-raw/li%202020")
    expect(embedFramePath("pdf-raw", "")).toBe("/nfmd")
  })

  it("外壳页地址上的参数 → 装哪个页面", () => {
    expect(shellParamsToFrame("?paper=li-2020-a")).toBe("/nfmd?slug=li-2020-a")
    expect(shellParamsToFrame("?paper=li-2020-a&view=vocab")).toBe("/nfmd/ontology")
    expect(shellParamsToFrame("?view=pdf-raw&paper=x")).toBe("/nfmd/pdf-raw/x")
    expect(shellParamsToFrame("")).toBe("/nfmd")
    expect(EMBED_PREFIX).toBe("/nfmd")
  })
})

describe("embedProtocol · 消息", () => {
  const origin = "https://nucpot.example"
  const frameWindow = {} as Window
  const message = (data: unknown, over: Partial<MessageEventInit> = {}) =>
    ({ origin, source: frameWindow, data, ...over }) as unknown as MessageEvent

  it("只认：同源 ＋ 就是外壳里那个框 ＋ 版本号与发送方标记都对 ＋ type 是字符串", () => {
    const good = { v: PROTOCOL_VERSION, source: "nfmd-embed", type: "state", state: {} }
    expect(isEmbedMessage(message(good), frameWindow, origin)).toBe(true)
    expect(isEmbedMessage(message(good, { origin: "https://evil.example" }), frameWindow, origin)).toBe(false)
    expect(isEmbedMessage(message(good), {} as Window, origin)).toBe(false)
    expect(isEmbedMessage(message(good), null, origin)).toBe(false)
    expect(isEmbedMessage(message({ ...good, v: 2 }), frameWindow, origin)).toBe(false)
    expect(isEmbedMessage(message({ ...good, source: "other" }), frameWindow, origin)).toBe(false)
    expect(isEmbedMessage(message({ ...good, type: 1 }), frameWindow, origin)).toBe(false)
    expect(isEmbedMessage(message("nfmd-embed"), frameWindow, origin)).toBe(false)
    expect(isEmbedMessage(message(null), frameWindow, origin)).toBe(false)
  })

  it("state：缺的、类型不对的一律当没有", () => {
    expect(toEmbedState({ paper: "p", tab: "review", record: "", page: 3, view: "vocab" })).toEqual({
      paper: "p",
      tab: "review",
      page: 3,
      view: "vocab",
    })
    expect(toEmbedState({ paper: 1, page: "7", page2: -1, tab: null })).toEqual({})
    expect(toEmbedState(null)).toEqual({})
    expect(toEmbedState("x")).toEqual({})
  })

  it("navigate：只认「换视图」与「去地址」两种", () => {
    expect(toNavigateTarget({ kind: "view", view: "vocab" })).toEqual({
      kind: "view",
      view: "vocab",
      slug: "",
    })
    expect(toNavigateTarget({ kind: "view", view: "nope", slug: "a" })).toEqual({
      kind: "view",
      view: "annotator",
      slug: "a",
    })
    expect(toNavigateTarget({ kind: "url", url: "/publications/1" })).toEqual({
      kind: "url",
      url: "/publications/1",
    })
    expect(toNavigateTarget({ kind: "url", url: "" })).toBeNull()
    expect(toNavigateTarget({ kind: "eval", code: "1" })).toBeNull()
    expect(toNavigateTarget(undefined)).toBeNull()
  })

  it("角色名给人看的写法", () => {
    expect(roleLabel("admin")).toBe("管理员")
    expect(roleLabel("domain_expert")).toBe("领域专家")
    expect(roleLabel(null)).toBe("无工作人员角色")
    expect(roleLabel("something_new")).toBe("something_new")
  })
})
