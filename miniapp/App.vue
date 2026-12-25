<script>
import { useUserStore } from './store/user'

export default {
  onLaunch() {
    // 冷启动恢复登录态；未登录时由各页面守卫跳登录页（tabBar 页无法用 navigateTo 拦截，故在 onShow 处理）
    useUserStore().restore()
  }
}
</script>

<style lang="scss">
@import './uni.scss';

page {
  background: $hx-bg;
  color: $hx-text;
  font-size: 30rpx;
  line-height: 1.6;
  font-family: -apple-system, 'PingFang SC', 'Microsoft YaHei', sans-serif;
}
.page { padding: 32rpx; box-sizing: border-box; }
.card {
  background: $hx-card;
  border: 1rpx solid $hx-card-border;
  border-radius: $hx-radius;
  padding: 32rpx;
}
.muted { color: $hx-muted; font-size: 26rpx; }
.btn-primary {
  background: $hx-terracotta;
  color: #fff;
  border-radius: 999rpx;
  font-size: 30rpx;
  padding: 8rpx 0;
  &::after { border: none; }
  &[disabled] { opacity: 0.45; }
}
.btn-ghost {
  background: #fff;
  color: $hx-text;
  border: 1rpx solid $hx-card-border;
  border-radius: 999rpx;
  font-size: 28rpx;
  &::after { border: none; }
}
.field-label { font-size: 28rpx; font-weight: 600; margin: 36rpx 0 16rpx; }
.field-input, .field-textarea {
  background: #fff;
  border: 1rpx solid $hx-card-border;
  border-radius: 16rpx;
  padding: 24rpx;
  font-size: 30rpx;
  width: 100%;
  box-sizing: border-box;
}
.field-textarea { min-height: 200rpx; }
.chip-row { display: flex; flex-wrap: wrap; gap: 16rpx; }
.chip {
  padding: 10rpx 28rpx;
  border-radius: 999rpx;
  background: #fff;
  border: 1rpx solid $hx-card-border;
  font-size: 27rpx;
  color: $hx-muted;
}
.chip.active { background: $hx-terracotta-soft; color: $hx-terracotta; border-color: $hx-terracotta; }
</style>
