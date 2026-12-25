<template>
  <view class="page">
    <view class="head">
      <text class="title">想念的人，都在这里</text>
      <text class="muted">点开一位，慢慢聊</text>
    </view>

    <view v-if="loading" class="muted center">加载中…</view>
    <EmptyState
      v-else-if="!list.length"
      title="还没有想念的人"
      desc="把 TA 的称呼和故事留下来，往后的日子里，随时回来聊聊。"
      action-text="创建第一位角色"
      @action="goCreate"
    />
    <view v-else class="list">
      <CharacterCard v-for="c in list" :key="c.id" :character="c" @tap="goChat" />
    </view>

    <button v-if="list.length" class="btn-ghost create-btn" @click="goCreate">＋ 再添加一位</button>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow, onPullDownRefresh } from '@dcloudio/uni-app'
import CharacterCard from '../../components/CharacterCard.vue'
import EmptyState from '../../components/EmptyState.vue'
import { useCharacterStore } from '../../store/character'
import { useUserStore } from '../../store/user'
import { toast } from '../../utils/request'

const store = useCharacterStore()
const loading = ref(false)
const list = computed(() => store.list)

async function load(force = false) {
  loading.value = !store.loaded
  try {
    await store.fetch(force)
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

onShow(() => {
  if (useUserStore().guard()) load(true)
})
onPullDownRefresh(async () => {
  await load(true)
  uni.stopPullDownRefresh()
})

const goCreate = () => uni.navigateTo({ url: '/pages/character/create' })
const goChat = (c) =>
  uni.navigateTo({ url: `/pages/chat/index?id=${c.id}&name=${encodeURIComponent(c.name)}` })
</script>

<style lang="scss" scoped>
.head { display: flex; flex-direction: column; gap: 8rpx; margin-bottom: 36rpx; }
.title { font-size: 40rpx; font-weight: 700; }
.list { display: flex; flex-direction: column; gap: 24rpx; }
.center { text-align: center; padding: 80rpx 0; }
.create-btn { margin-top: 36rpx; }
</style>
