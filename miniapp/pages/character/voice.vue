<template>
  <view class="page">
    <view class="card intro-card">
      <text class="intro-title">让 {{ name }} 的声音回来</text>
      <text class="muted">
        录一段或上传一段 TA 清晰说话的音频（建议 30 秒以上、少背景杂音），
        我们会克隆 TA 的声音，之后对话里的语音就是 TA 的声音了。
      </text>
      <view class="status-row">
        <text class="muted">当前状态</text>
        <text class="status" :class="status">{{ statusText }}</text>
      </view>
    </view>

    <view class="card section">
      <text class="section-title">方式一：现场录一段（读下面的话）</text>
      <text class="read-text">「{{ readText }}」</text>
      <button
        class="btn-ghost record-btn" :class="{ recording }"
        @touchstart.prevent="startRecord" @touchend.prevent="stopRecord"
        @mousedown.prevent="startRecord" @mouseup.prevent="stopRecord" @mouseleave="stopRecord"
      >
        {{ IS_H5 ? '现场录音（Web 暂不支持）' : recording ? `录音中 ${recordSeconds}s，松开结束` : '按住录音' }}
      </button>
      <view v-if="samplePath" class="sample-row">
        <text class="muted">已录好一段样本</text>
        <text class="link" @click="playSample">试听</text>
      </view>
    </view>

    <view class="card section">
      <text class="section-title">方式二：上传已有录音</text>
      <button class="btn-ghost" @click="chooseFile">{{ IS_H5 ? '从本地选择音频' : '从聊天文件 / 本地选择音频' }}</button>
      <text class="muted">支持 mp3 / wav / m4a 等常见格式</text>
    </view>

    <view class="card section">
      <text class="section-title">授权声明</text>
      <text class="muted">
        我确认：我是 {{ name }} 的近亲属（或已获得其近亲属同意），有权将 TA 的声音
        用于本小程序内的纪念陪伴对话；克隆声音仅在站内播放，不可导出；
        我可随时撤销授权，撤销后该音色将停止合成。
      </text>
      <label class="agree-row" @click="agreed = !agreed">
        <checkbox :checked="agreed" color="#C96F4A" />
        <text>我已阅读并同意以上声明</text>
      </label>
    </view>

    <button
      class="btn-primary submit" :loading="uploading"
      :disabled="!samplePath || !agreed || uploading" @click="submitClone"
    >
      开始克隆声音
    </button>

    <view v-if="status === 'ready'" class="card section">
      <text class="section-title">试听克隆声音</text>
      <input v-model="previewText" class="field-input" placeholder="想听 TA 说什么" maxlength="100" />
      <button class="btn-ghost" :loading="previewing" @click="preview">播放</button>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import { cloneVoice, voiceCloneStatus, synthesizeVoice } from '../../api'
import { toast } from '../../utils/request'
import { IS_H5, getRecorderManagerSafe } from '../../utils/platform'

const characterId = ref('')
const name = ref('TA')
const status = ref('none') // none | cloning | ready | failed
const agreed = ref(false)
const sampleDuration = ref(0)
const samplePath = ref('')
const recording = ref(false)
const recordSeconds = ref(0)
const uploading = ref(false)
const previewing = ref(false)
const previewText = ref('孩子，我在呢。最近过得好吗？')
const readText = '今天天气真好，院子里的花都开了。你小时候最爱在这儿跑来跑去，一晃都这么大了。'

let recorder = null
let timer = null
let pollTimer = null
let audioCtx = null

const statusText = computed(() => ({
  none: '尚未克隆',
  cloning: '克隆中，请稍等…',
  ready: '已就绪 ✓',
  failed: '克隆失败，可重新上传'
}[status.value] || status.value))

onLoad((q) => {
  characterId.value = q.id || ''
  name.value = decodeURIComponent(q.name || 'TA')
  refreshStatus()
})
onUnload(() => {
  clearInterval(timer)
  clearInterval(pollTimer)
  if (audioCtx) audioCtx.destroy()
})

async function refreshStatus() {
  try {
    const r = await voiceCloneStatus(characterId.value)
    status.value = r.status || (r.voice_asset_id ? 'ready' : 'none')
    if (status.value === 'cloning') startPolling()
  } catch (_) {
    status.value = 'none' // 接口异常时按未克隆展示，提交时会明确报错
  }
}
function startPolling() {
  clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    await refreshStatus()
    if (status.value !== 'cloning') clearInterval(pollTimer)
  }, 5000)
}

function startRecord() {
  if (recording.value) return // 触摸与鼠标事件可能先后触发，避免重复启动
  // H5 的 getRecorderManager 为 unsupported：降级提示，引导用下方上传
  recorder = getRecorderManagerSafe('Web 版暂不支持现场录音，请用下方上传已有录音')
  if (!recorder) return
  recorder.onStop((res) => {
    recording.value = false
    clearInterval(timer)
    if (res.duration < 3000) return toast('录音太短啦，至少读满几句')
    samplePath.value = res.tempFilePath
    sampleDuration.value = Math.round(res.duration / 1000)
  })
  recorder.onError(() => {
    recording.value = false
    clearInterval(timer)
    toast('录音失败，请检查麦克风权限')
  })
  recording.value = true
  recordSeconds.value = 0
  timer = setInterval(() => { recordSeconds.value += 1 }, 1000)
  recorder.start({ format: 'mp3', duration: 180000, sampleRate: 16000, numberOfChannels: 1 })
}
function stopRecord() {
  if (recorder && recording.value) recorder.stop()
}

function chooseFile() {
  // #ifdef H5
  // 浏览器无 chooseMessageFile（微信专有），改用 H5 支持的 chooseFile 选本地音频
  uni.chooseFile({
    count: 1,
    type: 'file',
    extension: ['mp3', 'wav', 'm4a', 'aac', 'amr'],
    success: (res) => { samplePath.value = res.tempFiles[0].path },
    fail: () => {}
  })
  return
  // #endif
  // #ifndef H5
  // 微信小程序从聊天记录选文件
  if (uni.chooseMessageFile) {
    uni.chooseMessageFile({
      count: 1,
      type: 'file',
      extension: ['mp3', 'wav', 'm4a', 'aac', 'amr'],
      success: (res) => { samplePath.value = res.tempFiles[0].path },
      fail: () => {}
    })
  } else {
    toast('当前环境不支持选文件，请用录音方式')
  }
  // #endif
}

function playSample() {
  if (!audioCtx) audioCtx = uni.createInnerAudioContext()
  audioCtx.src = samplePath.value
  audioCtx.play()
}

async function submitClone() {
  uploading.value = true
  try {
    const asset = await cloneVoice({
      characterId: characterId.value,
      characterName: name.value,
      filePath: samplePath.value,
      durationSeconds: sampleDuration.value || undefined,
      statement: `我是${name.value}的近亲属或已获其近亲属同意，授权将${name.value}的声音用于回响小程序纪念陪伴对话，站内播放不可导出，可随时撤销。`
    })
    status.value = asset.status || 'cloning'
    toast(status.value === 'ready' ? '声音克隆完成' : '样本已提交，正在克隆', 'success')
    if (status.value === 'cloning') startPolling()
  } catch (e) {
    toast(e.message || '上传失败')
  } finally {
    uploading.value = false
  }
}

async function preview() {
  previewing.value = true
  try {
    const r = await synthesizeVoice(characterId.value, previewText.value)
    const url = r.audio_url || r.voice_url
    if (!url) throw new Error('未返回音频')
    if (!audioCtx) audioCtx = uni.createInnerAudioContext()
    audioCtx.src = url
    audioCtx.play()
  } catch (e) {
    toast(e.message || '试听失败')
  } finally {
    previewing.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.intro-card { display: flex; flex-direction: column; gap: 16rpx; margin-bottom: 24rpx; }
.intro-title { font-size: 36rpx; font-weight: 700; }
.status-row { display: flex; justify-content: space-between; margin-top: 8rpx; }
.status { font-weight: 600; color: $hx-muted; }
.status.ready { color: $hx-sage; }
.status.cloning { color: $hx-terracotta; }
.agree-row { display: flex; align-items: center; gap: 12rpx; font-size: 28rpx; }
.status.failed { color: #c0392b; }
.section { display: flex; flex-direction: column; gap: 22rpx; margin-bottom: 24rpx; }
.section-title { font-weight: 600; font-size: 31rpx; }
.read-text { color: $hx-muted; line-height: 1.8; }
.record-btn.recording { background: $hx-terracotta; color: #fff; border-color: $hx-terracotta; }
.sample-row { display: flex; justify-content: space-between; }
.link { color: $hx-terracotta; }
.submit { margin: 8rpx 0 24rpx; }
</style>
