import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { getCapabilities } from '@/api'
import { useCapabilityStore } from '@/stores/capabilities'
import type { Capabilities } from '@/api/types'

vi.mock('@/api', () => ({ getCapabilities: vi.fn() }))

const capabilities: Capabilities = {
  llm: false,
  vlm: false,
  embedding: true,
  internet: false,
  search_mode: 'KEYWORD_ONLY',
  storage_mode: 'LOCAL',
  queue_mode: 'SYNC',
  messages: ['当前仅提供知识库证据检索'],
}

describe('能力状态', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.mocked(getCapabilities).mockReset()
  })

  it('保存后端能力与消息，并识别降级模式', async () => {
    vi.mocked(getCapabilities).mockResolvedValue(capabilities)
    const store = useCapabilityStore()
    await store.load()
    expect(store.data?.search_mode).toBe('KEYWORD_ONLY')
    expect(store.modeLabel).toBe('KEYWORD_ONLY')
    expect(store.degraded).toBe(true)
    expect(store.loaded).toBe(true)
    expect(store.error).toBe('')

    await store.load()
    expect(getCapabilities).toHaveBeenCalledTimes(1)
  })

  it('接口失败时保留真实错误并允许重试', async () => {
    vi.mocked(getCapabilities).mockRejectedValueOnce(new Error('能力服务离线')).mockResolvedValueOnce({ ...capabilities, llm: true, vlm: true, internet: true })
    const store = useCapabilityStore()
    await store.load()
    expect(store.error).toBe('能力服务离线')
    expect(store.loaded).toBe(false)

    await store.load(true)
    expect(store.error).toBe('')
    expect(store.data?.llm).toBe(true)
    expect(getCapabilities).toHaveBeenCalledTimes(2)
  })
})
