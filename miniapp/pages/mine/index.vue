<template>
  <view class="page">
    <view class="card user-card">
      <image v-if="user && user.avatar_url" class="avatar" :src="user.avatar_url" mode="aspectFill" />
      <view v-else class="avatar avatar-fallback">{{ nickname.slice(0, 1) }}</view>
      <view class="user-meta">
        <text class="nickname">{{ nickname }}</text>
        <text class="muted">{{ tierText }}</text>
      </view>
    </view>

    <view class="card menu">
      <view class="menu-item" @click="go('/pages/member/index')">
        <text>会员中心</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="go('/pages/letter/index')">
        <text>我的信件</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="go('/pages/character/create')">
        <text>创建角色</text><text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="go('/pages/privacy/index')">
        <text>数据与隐私</text><text class="arrow">›</text>
      </view>
    </view>

    <button class="btn-ghost logout" @click="logout">退出登录</button>
    <text class="muted version">回响 v0.1.0 · 念念不忘，必有回响</text>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { membershipMe } from '../../api'
import { useUserStore } from '../../store/user'

const userStore = useUserStore()
const user = computed(() => userStore.user)
const nickname = computed(() => userStore.nickname)
const tier = ref('free')
const tierText = computed(
  () => ({ free: '免费版', member: '会员', premium: '高级会员' }[tier.value] || '免费版')
)

onShow(async () => {
  if (!userStore.guard()) return
  try {
    const me = await membershipMe()
    if (me && me.tier) tier.value = me.tier
  } catch (_) { /* 会员接口未就绪时按免费版展示 */ }
})

const go = (url) => uni.navigateTo({ url })
function logout() {
  uni.showModal({
    title: '退出登录？',
    content: '你的角色和绳结都会保留，下次登录还在。',
    success: (res) => { if (res.confirm) userStore.logout() }
  })
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.user-card { display: flex; align-items: center; gap: 28rpx; margin-bottom: 28rpx; }
.avatar { width: 120rpx; height: 120rpx; border-radius: 50%; }
.avatar-fallback {
  display: flex; align-items: center; justify-content: center;
  background: $hx-terracotta-soft; color: $hx-terracotta; font-size: 48rpx; font-weight: 600;
}
.user-meta { display: flex; flex-direction: column; gap: 6rpx; }
.nickname { font-size: 36rpx; font-weight: 700; }
.menu { padding: 8rpx 32rpx; margin-bottom: 36rpx; }
.menu-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 32rpx 0; border-bottom: 1rpx solid $hx-card-border; font-size: 31rpx;
}
.menu-item:last-child { border-bottom: none; }
.arrow { color: $hx-muted; font-size: 38rpx; }
.logout { margin-bottom: 36rpx; }
.version { display: block; text-align: center; }
</style>
