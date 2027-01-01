import type { Metadata } from "next"
import { AnnotateShell } from "./AnnotateShell"

export const metadata: Metadata = {
  title: "标注与校对 - NucPot",
  description: "文献标注与校对（nfmd-check 嵌入样机）。",
}

// 与 /api-docs 同理（NFM-5418）：整页静态的话 Next 默认给一年的边缘缓存年限。
// 这一页的 HTML 不含任何按人变化的内容（登录与权限都在客户端判），可以短缓存。
export const revalidate = 300

/**
 * /annotate —— 文献标注与校对的外壳页（#453 嵌入样机，一次性补丁）。
 *
 * 不放在 (dashboard) 路由组里：那一组的布局会套一层窄容器和整页登录守卫，而这一页
 * 要的是「网站顶栏（根布局自带）＋下面整块给嵌入的应用」。登录与权限由页面自己
 * 先判后装（见 AnnotateShell）。用 div 不用 <main>：根布局已经渲染了 <main>。
 *
 * 可带参数：?paper=<标注库论文标识>，或 ?literature=<网站文献 id>（后端按 DOI／标题
 * 对号到标注库论文）；?view=vocab｜pdf-raw 直接开词表包视图或 PDF 原生视图。
 */
export default function AnnotatePage() {
  return <AnnotateShell />
}
