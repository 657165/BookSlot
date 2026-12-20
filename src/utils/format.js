// 时间展示格式化：后端时间统一存 UTC ISO 串（now_iso() → "2026-12-14T08:21:28.260Z"），
// 数据库默认值 CURRENT_TIMESTAMP 为无时区 UTC "YYYY-MM-DD HH:mm:ss"。
// 页面展示一律转成本机时区 "YYYY-MM-DD HH:mm"，避免把 UTC 原文/无时区串直接摊给用户。

const NAIVE = /^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?(\.\d+)?$/

export function formatDateTime(v) {
  if (v === null || v === undefined || v === '') return ''
  const s = String(v).trim()
  // 无时区串按 UTC 处理（与后端写入口径一致）
  const iso = NAIVE.test(s) ? s.replace(' ', 'T') + 'Z' : s
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return s
  const p = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

export default formatDateTime
