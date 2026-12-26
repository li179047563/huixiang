<template>
  <view class="page login">
    <view class="brand">
      <view class="echo-ring"><view class="echo-dot" /></view>
      <text class="app-name">回响</text>
      <text class="slogan">念念不忘，必有回响</text>
    </view>
    <button class="btn-primary login-btn" :loading="loading" :disabled="loading" @click="onLogin">
      {{ loginBtnText }}
    </button>
    <text v-if="IS_H5" class="muted agree">Web 本地开发模式：同一浏览器固定为同一账号</text>
    <text class="muted agree">登录即代表同意《用户协议》与《隐私政策》</text>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { wechatLogin } from '../../api'
import { useUserStore } from '../../store/user'
import { toast } from '../../utils/request'
import { IS_H5 } from '../../utils/platform'

const loading = ref(false)
const userStore = useUserStore()
// H5 无微信登录，按钮文案不误导为微信授权
const loginBtnText = IS_H5 ? '进入回响（本地开发）' : '微信一键登录'

onShow(() => {
  userStore.restore()
  if (userStore.isLoggedIn) uni.switchTab({ url: '/pages/home/index' })
})

// H5 本地开发 code 的 localStorage key：持久化后同一浏览器每次登录是同一账号。
// 后端未配置 AppID 时按 dev-{code} 派生 openid，故 code 必须稳定，不能每次新生成。
const H5_DEV_CODE_KEY = 'hx_h5_dev_code'
let h5DevCodeCache = ''

// #ifdef H5
function getStableH5DevCode() {
  if (h5DevCodeCache) return h5DevCodeCache
  let code = ''
  try {
    code = window.localStorage.getItem(H5_DEV_CODE_KEY) || ''
  } catch (_) { /* localStorage 不可用时走 uni storage 兜底 */ }
  if (!code) code = uni.getStorageSync(H5_DEV_CODE_KEY) || ''
  if (!code.startsWith('dev-h5-')) {
    const uuid = window.crypto && window.crypto.randomUUID
      ? window.crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}-${Math.random().toString(16).slice(2)}`
    code = `dev-h5-${uuid}`
    try { window.localStorage.setItem(H5_DEV_CODE_KEY, code) } catch (_) { /* 忽略，下行兜底 */ }
    uni.setStorageSync(H5_DEV_CODE_KEY, code)
  }
  h5DevCodeCache = code
  return code
}
// #endif

function getWechatCode() {
  // #ifdef H5
  // 浏览器无微信环境：直接用稳定的本地 dev code，不调 uni.login（H5 为 unsupported）
  return Promise.resolve(getStableH5DevCode())
  // #endif
  // #ifndef H5
  return new Promise((resolve) => {
    uni.login({
      provider: 'weixin',
      success: (res) => resolve(res.code),
      // 开发者工具无微信环境时用 dev code：后端未配置 AppID 时按 dev-{code} 派生 openid
      fail: () => resolve(`dev-${Date.now()}`)
    })
  })
  // #endif
}

async function onLogin() {
  loading.value = true
  try {
    const code = await getWechatCode()
    const { token, user } = await wechatLogin(code)
    userStore.setSession(token, user)
    uni.switchTab({ url: '/pages/home/index' })
  } catch (e) {
    toast(e.message || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.login { display: flex; flex-direction: column; align-items: center; padding-top: 220rpx; }
.brand { display: flex; flex-direction: column; align-items: center; gap: 20rpx; margin-bottom: 140rpx; }
.echo-ring {
  width: 150rpx; height: 150rpx; border-radius: 50%;
  border: 5rpx solid $hx-sage-soft; border-top-color: $hx-terracotta; border-right-color: $hx-terracotta;
  display: flex; align-items: center; justify-content: center;
}
.echo-dot { width: 26rpx; height: 26rpx; border-radius: 50%; background: $hx-terracotta; }
.app-name { font-size: 64rpx; font-weight: 700; letter-spacing: 12rpx; }
.slogan { color: $hx-muted; font-size: 28rpx; letter-spacing: 4rpx; }
.login-btn { width: 80%; }
.agree { margin-top: 36rpx; }
</style>
