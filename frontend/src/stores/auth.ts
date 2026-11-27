import { defineStore } from 'pinia'
import * as api from '../api'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: JSON.parse(localStorage.getItem('user') || 'null') as any,
  }),
  getters: {
    roles: (s): string[] => s.user?.roleCodes ?? [],
    isAdmin(): boolean { return this.roles.includes('ADMIN') },
    canOperate(): boolean {
      return this.roles.some((r) => ['ADMIN', 'OPERATOR'].includes(r))
    },
    canIssue(): boolean {
      return this.roles.some((r) => ['ADMIN', 'REVIEWER'].includes(r))
    },
  },
  actions: {
    async login(username: string, password: string) {
      const data = await api.login(username, password)
      this.token = data.accessToken
      this.user = data.user
      localStorage.setItem('token', this.token)
      localStorage.setItem('user', JSON.stringify(this.user))
    },
    async logout() {
      try { await api.logout() } catch { /* 忽略退出接口失败 */ }
      this.clear()
    },
    clear() {
      this.token = ''
      this.user = null
      localStorage.removeItem('token')
      localStorage.removeItem('user')
    },
  },
})
