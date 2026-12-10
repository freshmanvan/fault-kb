import { describe, expect, it, vi } from 'vitest'
import { AxiosError, type AxiosAdapter } from 'axios'
import { apiClient, getApiErrorMessage, TOKEN_KEY, USER_KEY } from '@/api/client'
import { diagnosisApi, inspectionApi, knowledgeApi, knowledgeTasksApi, uploadWordFiles } from '@/api'

function failingAdapter(status: number, detail: unknown): AxiosAdapter {
  return async (config) => {
    throw new AxiosError('请求失败', 'ERR_BAD_RESPONSE', config, undefined, {
      data: { detail }, status, statusText: String(status), headers: {}, config,
    })
  }
}

describe('API 客户端', () => {
  it('为请求附加 Bearer token', async () => {
    localStorage.setItem(TOKEN_KEY, 'test-token')
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config,
    }))
    await apiClient.get('/secure', { adapter })
    expect(adapter).toHaveBeenCalledOnce()
    expect(adapter.mock.calls[0][0].headers.Authorization).toBe('Bearer test-token')
  })

  it('401 时清除本地凭证并广播未授权事件', async () => {
    localStorage.setItem(TOKEN_KEY, 'expired-token')
    localStorage.setItem(USER_KEY, '{"username":"employee"}')
    const listener = vi.fn()
    window.addEventListener('auth:unauthorized', listener)
    await expect(apiClient.get('/secure', { adapter: failingAdapter(401, '登录已过期') })).rejects.toThrow()
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(USER_KEY)).toBeNull()
    expect(listener).toHaveBeenCalledOnce()
    window.removeEventListener('auth:unauthorized', listener)
  })

  it('403 时保留登录态并广播权限错误', async () => {
    localStorage.setItem(TOKEN_KEY, 'valid-token')
    const listener = vi.fn()
    window.addEventListener('auth:forbidden', listener)
    await expect(apiClient.get('/manager-only', { adapter: failingAdapter(403, '仅管理人员可操作') })).rejects.toThrow()
    expect(localStorage.getItem(TOKEN_KEY)).toBe('valid-token')
    expect(listener).toHaveBeenCalledOnce()
    expect((listener.mock.calls[0][0] as CustomEvent<string>).detail).toBe('仅管理人员可操作')
    window.removeEventListener('auth:forbidden', listener)
  })

  it('解析后端校验错误、嵌套错误和网络错误', () => {
    const validationError = new AxiosError('校验失败')
    validationError.response = { data: { detail: [{ msg: '故障现象不能为空' }] } } as never
    expect(getApiErrorMessage(validationError)).toBe('故障现象不能为空')
    const appError = new AxiosError('业务校验失败')
    appError.response = { data: { error: { message: 'Request validation failed', details: [{ msg: '请输入故障现象' }] } } } as never
    expect(getApiErrorMessage(appError)).toBe('Request validation failed：请输入故障现象')
    expect(getApiErrorMessage(new AxiosError('Network Error'))).toBe('无法连接后端服务，请确认服务已启动')
  })

  it('发送多轮追问并返回完整会话', async () => {
    const payload = { id: 7, status: 'ANALYZING', messages: [] }
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: payload, status: 202, statusText: 'Accepted', headers: {}, config,
    }))

    const previousAdapter = apiClient.defaults.adapter
    apiClient.defaults.adapter = adapter
    try {
      const response = await diagnosisApi.followUp(7, '已重新插紧网线，但仍提示通信失败')

      expect(adapter).toHaveBeenCalledOnce()
      const config = adapter.mock.calls[0][0]
      expect(config.method).toBe('post')
      expect(config.url).toBe('/diagnosis/sessions/7/messages')
      expect(JSON.parse(String(config.data))).toEqual({ input_text: '已重新插紧网线，但仍提示通信失败' })
      expect(response).toEqual(payload)
    } finally {
      apiClient.defaults.adapter = previousAdapter
    }
  })

  it('导入 Word 时携带知识库板块', async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { id: 9, library_type: 'PRODUCT' }, status: 202, statusText: 'Accepted', headers: {}, config,
    }))
    const previousAdapter = apiClient.defaults.adapter
    apiClient.defaults.adapter = adapter
    try {
      await uploadWordFiles([new File(['demo'], '产品知识.docx')], 'PRODUCT')
      const config = adapter.mock.calls[0][0]
      expect(config.url).toBe('/imports/word')
      const body = config.data as FormData
      expect(body.get('library_type')).toBe('PRODUCT')
      expect((body.get('files') as File).name).toBe('产品知识.docx')
    } finally {
      apiClient.defaults.adapter = previousAdapter
    }
  })

  it('按板块查询知识文档并调用模糊搜索', async () => {
    const calls: Array<Record<string, unknown>> = []
    const adapter = vi.fn<AxiosAdapter>(async (config) => {
      calls.push({ url: config.url, params: config.params })
      return { data: [], status: 200, statusText: 'OK', headers: {}, config }
    })
    const previousAdapter = apiClient.defaults.adapter
    apiClient.defaults.adapter = adapter
    try {
      await knowledgeApi.list({ library_type: 'QUALITY', query: '膨胀阀' })
      await knowledgeApi.search('膨胀阀', 'QUALITY')
      expect(calls[0].url).toBe('/knowledge/documents')
      expect(calls[0].params).toEqual({ library_type: 'QUALITY', query: '膨胀阀' })
      expect(calls[1].url).toBe('/knowledge/search')
      expect(calls[1].params).toEqual({ query: '膨胀阀', library_type: 'QUALITY' })
    } finally {
      apiClient.defaults.adapter = previousAdapter
    }
  })

  it('创建智能点检会话并提交追问', async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { id: 3, status: 'ANALYZING', messages: [] }, status: 202, statusText: 'Accepted', headers: {}, config,
    }))
    const previousAdapter = apiClient.defaults.adapter
    apiClient.defaults.adapter = adapter
    try {
      await inspectionApi.create('请生成防静电点检文件')
      await inspectionApi.followUp(3, '再增加一条每日点检项目')
      expect(adapter.mock.calls[0][0].url).toBe('/inspection/sessions')
      expect(JSON.parse(String(adapter.mock.calls[0][0].data))).toEqual({ input_text: '请生成防静电点检文件' })
      expect(adapter.mock.calls[1][0].url).toBe('/inspection/sessions/3/messages')
    } finally {
      apiClient.defaults.adapter = previousAdapter
    }
  })

  it('提交知识审核决定', async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { id: 11, status: 'APPROVED' }, status: 200, statusText: 'OK', headers: {}, config,
    }))
    const previousAdapter = apiClient.defaults.adapter
    apiClient.defaults.adapter = adapter
    try {
      await knowledgeTasksApi.decision(11, { decision: 'APPROVE', problem_detail: '详情', solution: '方案', comments: '' })
      const config = adapter.mock.calls[0][0]
      expect(config.url).toBe('/knowledge-tasks/11/decision')
      expect(JSON.parse(String(config.data))).toMatchObject({ decision: 'APPROVE', problem_detail: '详情', solution: '方案' })
    } finally {
      apiClient.defaults.adapter = previousAdapter
    }
  })
})
