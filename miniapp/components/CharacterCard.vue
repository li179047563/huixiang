<template>
  <!-- 角色卡按基准只显示：头像 / 名字 / 已陪伴 X 天 -->
  <view class="char-card" @click="$emit('tap', character)">
    <image v-if="character.avatar_url" class="avatar" :src="character.avatar_url" mode="aspectFill" />
    <view v-else class="avatar avatar-fallback">{{ initial }}</view>
    <view class="meta">
      <text class="name">{{ character.name }}</text>
      <text class="days">已陪伴 {{ character.accompanied_days ?? 0 }} 天</text>
    </view>
    <text class="arrow">›</text>
  </view>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ character: { type: Object, required: true } })
defineEmits(['tap'])
const initial = computed(() => (props.character.name || '回').slice(0, 1))
</script>

<style lang="scss" scoped>
@import '../uni.scss';
.char-card {
  display: flex; align-items: center; gap: 28rpx;
  background: $hx-card; border: 1rpx solid $hx-card-border;
  border-radius: $hx-radius; padding: 32rpx;
}
.avatar { width: 112rpx; height: 112rpx; border-radius: 50%; flex-shrink: 0; }
.avatar-fallback {
  display: flex; align-items: center; justify-content: center;
  background: $hx-sage-soft; color: $hx-sage; font-size: 44rpx; font-weight: 600;
}
.meta { flex: 1; display: flex; flex-direction: column; gap: 6rpx; }
.name { font-size: 34rpx; font-weight: 600; }
.days { font-size: 26rpx; color: $hx-muted; }
.arrow { color: $hx-muted; font-size: 40rpx; }
</style>
