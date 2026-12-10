export const statusText: Record<string, string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PENDING: '待处理',
  RUNNING: '处理中',
  PROCESSING: '处理中',
  ANALYZING: '分析中',
  COMPLETED: '已完成',
  SUCCEEDED: '成功',
  SUCCESS: '成功',
  FAILED: '失败',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  ARCHIVED: '已归档',
  APPROVED: '已通过',
  OPEN: '待处理',
  ACKNOWLEDGED: '已确认',
  CLOSED: '已关闭',
  RESOLVED: '已解决',
  PARTIAL: '部分解决',
  UNRESOLVED: '未解决',
}

export function translateStatus(value?: string | null) {
  if (!value) return '未知'
  return statusText[value.toUpperCase()] || value
}

export function statusType(value?: string | null): 'success' | 'warning' | 'danger' | 'info' | 'primary' {
  const status = value?.toUpperCase() || ''
  if (['PUBLISHED', 'COMPLETED', 'SUCCEEDED', 'SUCCESS', 'APPROVED', 'RESOLVED', 'CLOSED'].includes(status)) return 'success'
  if (['FAILED', 'REJECTED', 'UNRESOLVED', 'HIGH', 'CRITICAL'].includes(status)) return 'danger'
  if (['PENDING', 'PENDING_REVIEW', 'RUNNING', 'PROCESSING', 'ANALYZING', 'PARTIAL', 'OPEN'].includes(status)) return 'warning'
  return 'info'
}

export function riskType(level?: string): 'success' | 'warning' | 'danger' | 'info' {
  if (level === 'S3') return 'danger'
  if (level === 'S2') return 'warning'
  if (level === 'S1') return 'success'
  return 'info'
}

export function formatDate(value?: string | null, withTime = true) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    ...(withTime ? { hour: '2-digit', minute: '2-digit', hour12: false } : {}),
  }).format(date)
}

export function formatNumber(value: unknown) {
  const number = Number(value)
  return Number.isFinite(number) ? new Intl.NumberFormat('zh-CN').format(number) : '0'
}

export function percent(value: unknown) {
  const number = Number(value)
  if (!Number.isFinite(number)) return '0%'
  return `${number <= 1 ? (number * 100).toFixed(1) : number.toFixed(1)}%`
}

export function textValue(value: unknown, fallback = '—') {
  if (value === null || value === undefined || value === '') return fallback
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value)
  return fallback
}
