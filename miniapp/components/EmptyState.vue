<template>
  <view class="empty">
    <view class="ring" />
    <text class="title">{{ title }}</text>
    <text v-if="desc" class="desc">{{ desc }}</text>
    <button v-if="actionText" class="btn-primary action" @click="$emit('action')">{{ actionText }}</button>
  </view>
</template>

<script setup>
defineProps({
  title: { type: String, default: '这里还很安静' },
  desc: { type: String, default: '' },
  actionText: { type: String, default: '' }
})
defineEmits(['action'])
</script>

<style lang="scss" scoped>
@import '../uni.scss';
.empty { display: flex; flex-direction: column; align-items: center; padding: 120rpx 48rpx; gap: 16rpx; }
.ring {
  width: 96rpx; height: 96rpx; border-radius: 50%;
  border: 6rpx solid $hx-sage-soft; border-top-color: $hx-terracotta;
  margin-bottom: 16rpx;
}
.title { font-size: 32rpx; font-weight: 600; }
.desc { color: $hx-muted; font-size: 27rpx; text-align: center; }
.action { margin-top: 28rpx; padding: 4rpx 56rpx; }
</style>
