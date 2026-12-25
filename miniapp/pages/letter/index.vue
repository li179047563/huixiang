<template>
  <view class="page">
    <text class="intro muted">有些话当面说不出口，就写成信。TA 会慢慢读完，再回你。</text>

    <view v-if="!characterId" class="field-label">写给谁</view>
    <view v-if="!characterId" class="chip-row">
      <text
        v-for="c in characters" :key="c.id"
        class="chip" :class="{ active: targetId === c.id }"
        @click="targetId = c.id"
      >{{ c.name }}</text>
      <text v-if="!characters.length" class="muted">先去创建一位角色吧</text>
    </view>
    <text v-else class="to">写给 {{ characterName }}</text>

    <view class="field-label">标题</view>
    <input v-model="title" class="field-input" placeholder="如：写在清明前" maxlength="64" />
    <view class="field-label">正文</view>
    <textarea
      v-model="content" class="field-textarea tall"
      placeholder="亲爱的……&#10;&#10;（草稿会自动保存在本机）"
      maxlength="5000" @input="saveDraft"
    />
    <button
      class="btn-primary submit" :loading="sending"
      :disabled="!content.trim() || !effectiveTarget || sending" @click="send"
    >
      寄出这封信
    </button>

    <view v-if="letters.length" class="history">
      <text class="history-title">寄出的信</text>
      <view v-for="l in letters" :key="l.id" class="card letter-item">
        <text class="letter-title">{{ l.title || '无题' }}</text>
        <text class="muted">{{ formatDate(l.created_at) }}</text>
        <text class="letter-body">{{ l.content }}</text>
        <text v-if="l.reply" class="letter-reply">回信：{{ l.reply }}</text>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { listLetters, createLetter } from '../../api'
import { useCharacterStore } from '../../store/character'
import { toast } from '../../utils/request'

const characterId = ref('')
const characterName = ref('')
const targetId = ref('')
const title = ref('')
const content = ref('')
const sending = ref(false)
const letters = ref([])

const store = useCharacterStore()
const characters = computed(() => store.list)
const effectiveTarget = computed(() => characterId.value || targetId.value)
const draftKey = computed(() => `hx_letter_draft_${effectiveTarget.value || 'none'}`)
const formatDate = (s) => (s ? String(s).slice(0, 10) : '')

onLoad((q) => {
  characterId.value = q.id || ''
  characterName.value = decodeURIComponent(q.name || '')
})
onShow(async () => {
  await store.fetch().catch(() => {})
  const draft = uni.getStorageSync(draftKey.value)
  if (draft && !content.value) {
    title.value = draft.title || ''
    content.value = draft.content || ''
  }
  loadLetters()
})

async function loadLetters() {
  try {
    const data = await listLetters(effectiveTarget.value || undefined)
    letters.value = Array.isArray(data) ? data : data.items || []
  } catch (_) {
    letters.value = [] // 写信接口未就绪时只展示编辑区
  }
}

function saveDraft() {
  uni.setStorageSync(draftKey.value, { title: title.value, content: content.value })
}

async function send() {
  sending.value = true
  try {
    const letter = await createLetter({
      character_id: effectiveTarget.value,
      title: title.value.trim() || null,
      content: content.value.trim()
    })
    letters.value = [{ id: letter.id || Date.now(), title: title.value, content: content.value, created_at: new Date().toISOString(), ...letter }, ...letters.value]
    title.value = ''
    content.value = ''
    uni.removeStorageSync(draftKey.value)
    toast('信寄出啦', 'success')
  } catch (e) {
    toast(`寄信失败，草稿已保存在本机（${e.message}）`)
    saveDraft()
  } finally {
    sending.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.intro { display: block; margin-bottom: 12rpx; }
.to { font-size: 34rpx; font-weight: 600; }
.tall { min-height: 420rpx; line-height: 1.9; }
.submit { margin-top: 44rpx; }
.history { margin-top: 56rpx; display: flex; flex-direction: column; gap: 24rpx; }
.history-title { font-size: 34rpx; font-weight: 700; }
.letter-item { display: flex; flex-direction: column; gap: 10rpx; }
.letter-title { font-weight: 600; font-size: 32rpx; }
.letter-body { white-space: pre-wrap; line-height: 1.8; }
.letter-reply { color: $hx-sage; white-space: pre-wrap; line-height: 1.8; }
</style>
