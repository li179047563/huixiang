<template>
  <view class="page login">
    <view class="brand">
      <view class="echo-ring"><view class="echo-dot" /></view>
      <text class="app-name">回响</text>
      <text class="slogan">念念不忘，必有回响</text>
    </view>
    <button class="btn-primary login-btn" :loading="loading" :disabled="loading" @click="onLogin">
      微信一键登录
    </button>
    <text class="muted agree">登录即代表同意《用户协议》与《隐私政策》</text>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { wechatLogin } from '../../api'
import { useUserStore } from '../../store/user'
import { toast } from '../../utils/request'

const loading = ref(false)
const userStore = useUserStore()

onShow(() => {
  userStore.restore()
  if (userStore.isLoggedIn) uni.switchTab({ url: '/pages/home/index' })
})

function getWechatCode() {
  return new Promise((resolve) => {
    uni.login({
      provider: 'weixin',
      success: (res) => resolve(res.code),
      // H5/开发者工具无微信环境时用 dev code：后端未配置 AppID 时按 dev-{code} 派生 openid
      fail: () => resolve(`dev-${Date.now()}`)
    })
  })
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
