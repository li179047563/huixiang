import axios from 'axios'
import { ElMessage } from 'element-plus'
import router from '../router'

const TOKEN_KEY = 'hx_admin_token'
export const getAdminToken = () => localStorage.getItem(TOKEN_KEY) || ''
export const setAdminToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearAdminToken = () => localStorage.removeItem(TOKEN_KEY)

/**
 * B 端请求封装：统一带 X-Admin-Token 头（后端 /api/admin/* 约定）。
 * 401/403 跳登录页；错误信息取 FastAPI 的 detail。
 */
const request = axios.create({ baseURL: '', timeout: 30000 })

request.interceptors.request.use((config) => {
  const token = getAdminToken()
  if (token) config.headers['X-Admin-Token'] = token
  if (config.params) {
    for (const k of Object.keys(config.params)) {
      const v = config.params[k]
      if (v === '' || v === null || v === undefined) delete config.params[k]
    }
  }
  return config
})

request.interceptors.response.use(
  (res) => res.data,
  (error) => {
    const status = error.response && error.response.status
    const detail = error.response && error.response.data && error.response.data.detail
    const message =
      (typeof detail === 'string' && detail) ||
      (status === 404 ? '接口尚未就绪（404），后端并行开发中' : null) ||
      error.message ||
      '请求失败'
    if (status === 401 || status === 403) {
      clearAdminToken()
      if (router.currentRoute.value.path !== '/login') router.replace('/login')
    }
    // silent 请求（如各页首屏探测）不弹 toast，由页面自己降级展示
    if (!error.config || !error.config.silent) ElMessage.error(message)
    const err = new Error(message)
    err.status = status
    return Promise.reject(err)
  }
)

export default request

/** 归一列表响应：数组 | { items, total } | { list, total } -> { items, total } */
export function normalizeList(data) {
  if (Array.isArray(data)) return { items: data, total: data.length }
  if (data && typeof data === 'object') {
    const items = data.items || data.list || data.results || []
    return { items, total: data.total ?? items.length }
  }
  return { items: [], total: 0 }
}
