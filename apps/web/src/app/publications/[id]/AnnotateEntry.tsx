"use client"

import { useEffect, useState } from "react"
import { Button } from "antd"

/**
 * 文献详情页的「标注与校对」入口（#453 嵌入样机，一次性补丁）。
 *
 * 显隐只看角色（登录且是工作人员四角色之一）：12-20 试用反馈——原来按钮只在
 * 「这篇已在标注库对号」时出现，演示里大部分文献没对号，入口就看不见了。
 * 能不能进某一篇由外壳页「先判后装」回答：没对号的论文点进去会得到
 * 「这篇网站文献还没有标注档案」的解释屏。没登录或接口出错时不出声。
 */
const ANNOTATE_ROLES = ['admin', 'editor', 'reviewer', 'domain_expert']

export function AnnotateEntry({ literatureId }: { readonly literatureId: string }) {
  const [open, setOpen] = useState(false)

  useEffect(() => {
    let alive = true
    const check = async () => {
      try {
        const res = await fetch('/api/v1/auth/me', { credentials: 'include', cache: 'no-store' })
        if (!alive || !res.ok) return
        const body = (await res.json()) as { data?: { blog_role?: string | null } }
        const role = body.data?.blog_role ?? null
        if (alive && role !== null && ANNOTATE_ROLES.includes(role)) setOpen(true)
      } catch {
        // 网络错误：不显示入口
      }
    }
    void check()
    return () => {
      alive = false
    }
  }, [literatureId])

  if (!open) return null
  return <Button href={`/annotate?literature=${encodeURIComponent(literatureId)}`}>标注与校对</Button>
}
