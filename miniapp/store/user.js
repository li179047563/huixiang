import { defineStore } from 'pinia'
import { getToken, setToken, clearToken } from '../utils/request'

export const useUserStore = defineStore('user', {
  state: () => ({ token: '', user: null }),
  getters: {
    isLoggedIn: (s) => !!s.token,
    nickname: (s) => (s.user && s.user.nickname) || '回响用户'
  },
  actions: {
    restore() {
      this.token = getToken()
      this.user = uni.getStorageSync('hx_user') || null
    },
    setSession(token, user) {
      this.token = token
      this.user = user || null
      setToken(token)
      if (user) uni.setStorageSync('hx_user', user)
    },
    logout() {
      this.token = ''
      this.user = null
      clearToken()
      uni.removeStorageSync('hx_user')
      uni.reLaunch({ url: '/pages/login/index' })
    },
    /** 页面守卫：未登录跳登录页，返回是否已登录 */
    guard() {
      if (!this.token) this.restore()
      if (!this.token) {
        uni.reLaunch({ url: '/pages/login/index' })
        return false
      }
      return true
    }
  }
})
