<template>
  <view class="page">
    <view v-if="loading" class="muted center">加载中…</view>
    <template v-else-if="character">
      <view class="card head-card">
        <image v-if="character.avatar_url" class="avatar" :src="character.avatar_url" mode="aspectFill" />
        <view v-else class="avatar avatar-fallback">{{ character.name.slice(0, 1) }}</view>
        <text class="name">{{ character.name }}</text>
        <text class="muted">已陪伴 {{ character.accompanied_days ?? 0 }} 天</text>
      </view>

      <!-- 只展示用户自己填写的角色信息；记忆与知识库不对 C 端展示 -->
      <view class="card info">
        <view class="row"><text class="label">关系</text><text>{{ character.relation || '—' }}</text></view>
        <view class="row"><text class="label">TA 如何称呼我</text><text>{{ character.call_me || '—' }}</text></view>
        <view v-if="character.description_mode === 'simple'" class="block">
          <text class="label">关于 TA</text>
          <text class="body">{{ character.simple_description || '还没有写下 TA 的故事' }}</text>
        </view>
        <template v-else>
          <view class="block">
            <text class="label">生平经历</text>
            <text class="body">{{ character.life_timeline || '—' }}</text>
          </view>
          <view class="block">
            <text class="label">性格与口头禅</text>
            <text class="body">{{ character.personality || '—' }}</text>
          </view>
        </template>
      </view>

      <view class="actions">
        <button class="btn-primary" @click="goChat">去聊聊</button>
        <button class="btn-ghost" @click="goEdit">编辑信息</button>
        <button class="btn-ghost" @click="goVoice">声音克隆</button>
        <button class="btn-ghost" @click="goLetter">给 TA 写信</button>
        <button class="btn-ghost danger" @click="confirmDelete">删除角色</button>
      </view>
    </template>
    <EmptyState v-else title="没有找到这位角色" desc="可能已经被删除了。" />
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import EmptyState from '../../components/EmptyState.vue'
import { getCharacter, deleteCharacter } from '../../api'
import { useCharacterStore } from '../../store/character'
import { toast } from '../../utils/request'

const id = ref('')
const character = ref(null)
const loading = ref(true)

async function load() {
  try {
    character.value = await getCharacter(id.value)
  } catch (e) {
    character.value = useCharacterStore().byId(id.value)
    if (!character.value) toast(e.message)
  } finally {
    loading.value = false
  }
}
onLoad((q) => { id.value = q.id || '' })
onShow(load)

const goChat = () =>
  uni.navigateTo({ url: `/pages/chat/index?id=${id.value}&name=${encodeURIComponent(character.value.name)}` })
const goEdit = () => uni.navigateTo({ url: `/pages/character/create?id=${id.value}` })
const goVoice = () =>
  uni.navigateTo({ url: `/pages/character/voice?id=${id.value}&name=${encodeURIComponent(character.value.name)}` })
const goLetter = () =>
  uni.navigateTo({ url: `/pages/letter/index?id=${id.value}&name=${encodeURIComponent(character.value.name)}` })

function confirmDelete() {
  uni.showModal({
    title: `删除「${character.value.name}」？`,
    content: '删除后将无法再与 TA 对话，此操作不可恢复。',
    confirmText: '删除',
    confirmColor: '#C96F4A',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await deleteCharacter(id.value)
        useCharacterStore().fetch(true)
        toast('已删除', 'success')
        setTimeout(() => uni.switchTab({ url: '/pages/home/index' }), 600)
      } catch (e) {
        toast(e.message)
      }
    }
  })
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.center { text-align: center; padding: 80rpx 0; }
.head-card {
  display: flex; flex-direction: column; align-items: center; gap: 12rpx; margin-bottom: 24rpx;
  padding: 48rpx 32rpx;
}
.avatar { width: 160rpx; height: 160rpx; border-radius: 50%; }
.avatar-fallback {
  display: flex; align-items: center; justify-content: center;
  background: $hx-sage-soft; color: $hx-sage; font-size: 64rpx; font-weight: 600;
}
.name { font-size: 40rpx; font-weight: 700; }
.info { display: flex; flex-direction: column; gap: 28rpx; margin-bottom: 32rpx; }
.row { display: flex; justify-content: space-between; gap: 32rpx; }
.label { color: $hx-muted; font-size: 27rpx; flex-shrink: 0; }
.block { display: flex; flex-direction: column; gap: 10rpx; }
.body { line-height: 1.8; white-space: pre-wrap; }
.actions { display: flex; flex-direction: column; gap: 20rpx; }
.danger { color: #c0392b; }
</style>
