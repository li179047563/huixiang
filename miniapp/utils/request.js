import { BASE_URL } from './config'

const TOKEN_KEY = 'hx_token'

export const getToken = () => uni.getStorageSync(TOKEN_KEY) || ''
export const setToken = (t) => uni.setStorageSync(TOKEN_KEY, t)
export const clearToken = () => uni.removeStorageSync(TOKEN_KEY)

let redirectingToLogin = false
function handleUnauthorized() {
  clearToken()
  uni.removeStorageSync('hx_user')
  if (redirectingToLogin) return
  redirectingToLogin = true
  uni.reLaunch({
    url: '/pages/login/index',
    complete: () => { redirectingToLogin = false }
  })
}

// FastAPI 错误体：{ detail: string | [{msg}] }，统一抽成可读文案
export function errorMessage(data, fallback = '请求失败，请稍后再试') {
  const d = data && data.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d.length) return d.map((x) => x.msg || '').filter(Boolean).join('；') || fallback
  return (data && (data.message || data.msg)) || fallback
}

/**
 * 统一请求封装：自动带 Authorization: Bearer <token>，401 跳登录。
 * 返回 Promise<响应体>；非 2xx reject Error(message)，err.statusCode 可判状态。
 */
export function request({ url, method = 'GET', data, header = {}, timeout = 30000 }) {
  return new Promise((resolve, reject) => {
    const token = getToken()
    uni.request({
      url: BASE_URL + url,
      method,
      data,
      timeout,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...header
      },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) return resolve(res.data)
        if (res.statusCode === 401) handleUnauthorized()
        const err = new Error(errorMessage(res.data, `请求失败（${res.statusCode}）`))
        err.statusCode = res.statusCode
        err.data = res.data
        reject(err)
      },
      fail: (e) => {
        const err = new Error('网络连接失败，请检查后端服务是否启动')
        err.cause = e
        reject(err)
      }
    })
  })
}

/** 文件上传（语音消息 / 声音克隆样本），formData 为额外字段 */
export function uploadFile({ url, filePath, name = 'file', formData = {} }) {
  return new Promise((resolve, reject) => {
    const token = getToken()
    uni.uploadFile({
      url: BASE_URL + url,
      filePath,
      name,
      formData,
      header: token ? { Authorization: `Bearer ${token}` } : {},
      success: (res) => {
        let data = res.data
        try { data = JSON.parse(res.data) } catch (_) { /* 非 JSON 原样返回 */ }
        if (res.statusCode >= 200 && res.statusCode < 300) return resolve(data)
        if (res.statusCode === 401) handleUnauthorized()
        const err = new Error(errorMessage(data, `上传失败（${res.statusCode}）`))
        err.statusCode = res.statusCode
        reject(err)
      },
      fail: () => reject(new Error('上传失败，请检查网络'))
    })
  })
}

export const toast = (title, icon = 'none') => uni.showToast({ title, icon, duration: 2200 })
