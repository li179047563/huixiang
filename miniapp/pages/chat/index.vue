<template>
  <view class="chat-page">
    <view class="chat-head">
      <text class="chat-name">{{ characterName }}</text>
      <text class="muted link" @click="goProfile">角色信息</text>
    </view>

    <scroll-view class="messages" scroll-y :scroll-into-view="anchor" :scroll-with-animation="true">
      <view v-if="initError" class="tip-card">
        <text>{{ initError }}</text>
        <button class="btn-ghost retry" @click="init">重试</button>
      </view>
      <view v-for="m in messages" :key="m.id" :id="`msg-${m.id}`" class="row" :class="m.role">
        <view class="bubble" :class="m.role">
          <text v-if="m.content">{{ m.content }}</text>
          <text v-else class="muted">正在想你说的话…</text>
          <view v-if="m.audio_url" class="voice-play" @click="playAudio(m.audio_url)">
            <text>▶ 播放语音</text>
          </view>
          <view
            v-else-if="m.role === 'assistant' && m.content"
            class="voice-play muted"
            @click="speak(m)"
          >
            <text>🔊 听 TA 说</text>
          </view>
        </view>
      </view>
      <view id="msg-bottom" class="bottom-anchor" />
    </scroll-view>

    <view class="composer">
      <button
        class="voice-btn"
        :class="{ recording }"
        @touchstart.prevent="startRecord"
        @touchend.prevent="stopRecord"
        @mousedown.prevent="startRecord"
        @mouseup.prevent="stopRecord"
        @mouseleave="stopRecord"
      >
        {{ IS_H5 ? '语音（Web 暂不支持）' : recording ? '松开发送' : '按住说话' }}
      </button>
      <input
        v-model="draft"
        class="text-input"
        placeholder="想对 TA 说点什么…"
        confirm-type="send"
        :disabled="sending"
        @confirm="send"
      />
      <button class="btn-primary send-btn" :disabled="!draft.trim() || sending" @click="send">发送</button>
    </view>
  </view>
</template>

<script setup>
import { nextTick, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import {
  openConversation, listMessages, streamMessage, transcribeVoice, synthesizeVoice, normalizeMessage
} from '../../api'
import { toast } from '../../utils/request'
import { IS_H5, getRecorderManagerSafe } from '../../utils/platform'

const characterId = ref('')
const characterName = ref('对话')
const sessionId = ref('')
const messages = ref([])
const draft = ref('')
const sending = ref(false)
const recording = ref(false)
const initError = ref('')
const anchor = ref('')

let recorder = null
let audioCtx = null

onLoad((q) => {
  characterId.value = q.id || ''
  characterName.value = decodeURIComponent(q.name || '对话')
  uni.setNavigationBarTitle({ title: characterName.value })
  init()
})
onUnload(() => {
  if (audioCtx) audioCtx.destroy()
})

async function init() {
  initError.value = ''
  try {
    const conversation = await openConversation(characterId.value)
    sessionId.value = conversation.id
    const history = await listMessages(sessionId.value).catch(() => [])
    messages.value = history.length
      ? history
      : [normalizeMessage({ role: 'assistant', content: '你来啦。今天想聊点什么？' })]
    scrollBottom()
  } catch (e) {
    // 对话接口并行开发中：未就绪时给出明确提示而非白屏
    initError.value = `对话暂时连不上（${e.message}）。请确认后端已启动后重试。`
  }
}

function scrollBottom() {
  nextTick(() => {
    anchor.value = ''
    nextTick(() => { anchor.value = 'msg-bottom' })
  })
}

async function send() {
  const content = draft.value.trim()
  if (!content || sending.value) return
  if (!sessionId.value) return toast('对话尚未连接')
  draft.value = ''
  sending.value = true
  messages.value.push(normalizeMessage({ role: 'user', content }))
  const reply = normalizeMessage({ role: 'assistant', content: '' })
  messages.value.push(reply)
  scrollBottom()
  try {
    const { mode } = await streamMessage(sessionId.value, content, (delta) => {
      reply.content += delta
      scrollBottom()
    })
    if (mode === 'care') toast('TA 听到了你的难过，慢慢来')
    if (mode === 'blocked') toast('这条消息被安全规则拦下了')
    if (!reply.content) reply.content = '……'
  } catch (e) {
    reply.content = ''
    toast(e.message || '发送失败')
    messages.value = messages.value.filter((m) => m.id !== reply.id)
    draft.value = content // 失败回填，避免用户重打
  } finally {
    sending.value = false
    scrollBottom()
  }
}

/* ---- 语音消息：按住录音，松开上传 ---- */
function startRecord() {
  if (recording.value) return // 触摸与鼠标事件可能先后触发，避免重复启动
  if (!sessionId.value) return toast('对话尚未连接')
  // H5 的 getRecorderManager 为 unsupported：降级提示，不崩溃
  recorder = getRecorderManagerSafe('Web 版暂不支持录音，请先打字聊天')
  if (!recorder) return
  recorder.onStop(async (res) => {
    recording.value = false
    if (!res.tempFilePath || res.duration < 800) return toast('说话时间太短啦')
    sending.value = true
    const userMsg = normalizeMessage({ role: 'user', content: '🎤 语音消息（转写中…）' })
    messages.value.push(userMsg)
    const reply = normalizeMessage({ role: 'assistant', content: '' })
    messages.value.push(reply)
    scrollBottom()
    try {
      const { text } = await transcribeVoice(res.tempFilePath, Math.round(res.duration / 1000))
      userMsg.content = text || '🎤 语音消息'
      await streamMessage(
        sessionId.value, text || '（语音消息）',
        (delta) => { reply.content += delta; scrollBottom() },
        { contentType: 'voice' }
      )
      if (!reply.content) reply.content = '……'
    } catch (e) {
      messages.value = messages.value.filter((m) => m.id !== reply.id)
      toast(e.message || '语音发送失败')
    } finally {
      sending.value = false
      scrollBottom()
    }
  })
  recorder.onError(() => {
    recording.value = false
    toast('录音失败，请检查麦克风权限')
  })
  recording.value = true
  recorder.start({ format: 'mp3', duration: 60000 })
}
function stopRecord() {
  if (recorder && recording.value) recorder.stop()
}

/* ---- 语音播放 / TTS ---- */
function playAudio(url) {
  if (!audioCtx) audioCtx = uni.createInnerAudioContext()
  audioCtx.src = url
  audioCtx.play()
}
async function speak(m) {
  try {
    uni.showLoading({ title: '合成声音中' })
    const r = await synthesizeVoice(characterId.value, m.content)
    const url = r.audio_url || r.voice_url
    if (!url) throw new Error('未返回音频')
    m.audio_url = url
    playAudio(url)
  } catch (e) {
    toast(e.message || '声音合成失败（可能尚未克隆声音）')
  } finally {
    uni.hideLoading()
  }
}

const goProfile = () => uni.navigateTo({ url: `/pages/character/profile?id=${characterId.value}` })
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.chat-page { display: flex; flex-direction: column; height: 100vh; }
.chat-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 24rpx 32rpx; background: #fff; border-bottom: 1rpx solid $hx-card-border;
}
.chat-name { font-size: 34rpx; font-weight: 600; }
.link { color: $hx-sage; }
.messages { flex: 1; padding: 28rpx 32rpx; box-sizing: border-box; }
.row { display: flex; margin-bottom: 24rpx; }
.row.user { justify-content: flex-end; }
.bubble {
  max-width: 76%; padding: 22rpx 28rpx; border-radius: 24rpx;
  font-size: 30rpx; word-break: break-all; white-space: pre-wrap;
}
.bubble.assistant { background: #fff; border: 1rpx solid $hx-card-border; border-top-left-radius: 8rpx; }
.bubble.user { background: $hx-terracotta-soft; border-top-right-radius: 8rpx; }
.voice-play { margin-top: 14rpx; font-size: 26rpx; color: $hx-terracotta; }
.tip-card {
  background: $hx-card; border-radius: $hx-radius; padding: 32rpx;
  display: flex; flex-direction: column; gap: 20rpx; margin-bottom: 24rpx;
}
.retry { align-self: flex-start; padding: 0 40rpx; }
.bottom-anchor { height: 8rpx; }
.composer {
  display: flex; gap: 16rpx; align-items: center;
  padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom));
  background: #fff; border-top: 1rpx solid $hx-card-border;
}
.voice-btn {
  flex-shrink: 0; background: $hx-sage-soft; color: $hx-sage;
  border-radius: 999rpx; font-size: 26rpx; padding: 0 28rpx; line-height: 76rpx;
  &::after { border: none; }
  &.recording { background: $hx-terracotta; color: #fff; }
}
.text-input {
  flex: 1; background: $hx-card; border-radius: 999rpx;
  padding: 18rpx 28rpx; font-size: 30rpx;
}
.send-btn { flex-shrink: 0; padding: 0 40rpx; line-height: 76rpx; }
</style>
