import { defineStore } from 'pinia'
import { getCapabilities } from '@/api'
import { getApiErrorMessage } from '@/api/client'
import type { Capabilities } from '@/api/types'

export const useCapabilityStore = defineStore('capabilities', {
  state: () => ({
    data: null as Capabilities | null,
    loading: false,
    loaded: false,
    error: '',
  }),
  getters: {
    degraded: (state) => Boolean(state.data && (!state.data.llm || !state.data.vlm || !state.data.embedding || !state.data.internet)),
    modeLabel: (state) => state.data?.search_mode || '等待检测',
  },
  actions: {
    async load(force = false) {
      if (this.loading || (this.loaded && !force)) return
      this.loading = true
      this.error = ''
      try {
        this.data = await getCapabilities()
        this.loaded = true
      } catch (error) {
        this.error = getApiErrorMessage(error)
      } finally {
        this.loading = false
      }
    },
  },
})
