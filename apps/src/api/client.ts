import axios, { AxiosError } from 'axios'

export const TOKEN_KEY = 'fdd_access_token'
export const USER_KEY = 'fdd_user'

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 30000,
})

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      window.dispatchEvent(new CustomEvent('auth:unauthorized'))
    }
    if (error.response?.status === 403) {
      window.dispatchEvent(new CustomEvent('auth:forbidden', { detail: getApiErrorMessage(error) }))
    }
    return Promise.reject(error)
  },
)

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as {
      detail?: unknown
      message?: unknown
      error?: { message?: unknown; details?: unknown }
    } | undefined
    if (typeof data?.detail === 'string') return data.detail
    if (Array.isArray(data?.detail)) {
      return data.detail.map((item) => item?.msg || item?.message || JSON.stringify(item)).join('；')
    }
    if (typeof data?.error?.message === 'string') {
      const details = data.error.details
      if (typeof details === 'string' && details) return `${data.error.message}：${details}`
      if (Array.isArray(details) && details.length) {
        const messages = details.map((item) => item?.msg || item?.message || JSON.stringify(item)).join('；')
        return `${data.error.message}：${messages}`
      }
      return data.error.message
    }
    if (typeof data?.message === 'string') return data.message
    if (error.code === 'ECONNABORTED') return '请求超时，请检查服务状态后重试'
    if (error.response?.status === 401) return '登录状态已失效，请重新登录'
    if (error.response?.status === 403) return '当前账号无权执行此操作'
    if (error.response?.status === 404) return '请求的资源不存在或已被移除'
    if (error.response?.status && error.response.status >= 500) return '服务暂时不可用，请稍后重试'
    if (!error.response) return '无法连接后端服务，请确认服务已启动'
  }
  return error instanceof Error ? error.message : '操作失败，请稍后重试'
}

export function asArray<T>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[]
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>
    if (Array.isArray(record.items)) return record.items as T[]
    if (Array.isArray(record.results)) return record.results as T[]
    if (Array.isArray(record.data)) return record.data as T[]
  }
  return []
}

export function toNumber(value: unknown, fallback = 0): number {
  const number = Number(value)
  return Number.isFinite(number) ? number : fallback
}
