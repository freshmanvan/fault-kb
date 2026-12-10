import { defineStore } from 'pinia'
import { authApi } from '@/api'
import { TOKEN_KEY, USER_KEY } from '@/api/client'
import type { User } from '@/api/types'

function storedUser(): User | null {
  try {
    const value = localStorage.getItem(USER_KEY)
    return value ? JSON.parse(value) as User : null
  } catch {
    localStorage.removeItem(USER_KEY)
    return null
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem(TOKEN_KEY) || '',
    user: storedUser(),
    loading: false,
  }),
  getters: {
    isAuthenticated: (state) => Boolean(state.token),
    isManager: (state) => state.user?.role === 'manager',
    homePath: (state) => state.user?.role === 'manager' ? '/dashboard' : '/diagnosis',
  },
  actions: {
    async login(username: string, password: string) {
      this.loading = true
      try {
        const result = await authApi.login(username, password)
        this.token = result.access_token
        this.user = result.user
        localStorage.setItem(TOKEN_KEY, result.access_token)
        localStorage.setItem(USER_KEY, JSON.stringify(result.user))
        return result.user
      } finally {
        this.loading = false
      }
    },
    async fetchMe() {
      const user = await authApi.me()
      this.user = user
      localStorage.setItem(USER_KEY, JSON.stringify(user))
      return user
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
    },
  },
})
