<template>
  <view class="page">
    <text class="intro muted">
      不用准备照片，也不用导入聊天记录。写下称呼和你记得的 TA，就够了。
    </text>

    <view class="field-label">TA 的称呼 *</view>
    <input v-model="form.name" class="field-input" placeholder="如：妈妈、外婆、老陈" maxlength="64" />

    <view class="field-label">你们的关系</view>
    <view class="chip-row">
      <text
        v-for="r in relations" :key="r"
        class="chip" :class="{ active: form.relation === r }"
        @click="form.relation = r"
      >{{ r }}</text>
    </view>
    <input v-model="form.relation" class="field-input mt" placeholder="也可以自己写，如：陪我长大的邻居奶奶" maxlength="64" />

    <view class="field-label">TA 如何称呼我</view>
    <input v-model="form.call_me" class="field-input" placeholder="如：小宝、阿宁、闺女" maxlength="64" />

    <view class="field-label">描述 TA 的方式</view>
    <view class="mode-switch">
      <view class="mode" :class="{ active: form.description_mode === 'simple' }" @click="form.description_mode = 'simple'">
        <text class="mode-name">简易</text>
        <text class="muted">一段话写下 TA</text>
      </view>
      <view class="mode" :class="{ active: form.description_mode === 'detailed' }" @click="form.description_mode = 'detailed'">
        <text class="mode-name">详细</text>
        <text class="muted">生平 + 性格口头禅</text>
      </view>
    </view>

    <template v-if="form.description_mode === 'simple'">
      <view class="field-label">用一段话描述 TA</view>
      <textarea
        v-model="form.simple_description" class="field-textarea tall"
        placeholder="如：妈妈是小学老师，说话温温柔柔的，最爱做红烧肉。总念叨我多穿点，笑起来眼睛弯弯的。"
        maxlength="2000"
      />
    </template>
    <template v-else>
      <view class="field-label">生平经历</view>
      <textarea
        v-model="form.life_timeline" class="field-textarea tall"
        placeholder="按时间写写 TA 的人生：出生、求学、工作、成家、重要的年份与事情…"
        maxlength="5000"
      />
      <view class="field-label">性格与口头禅</view>
      <textarea
        v-model="form.personality" class="field-textarea"
        placeholder="如：性子急但心软，口头禅是「没事没事」，生气时爱说反话。"
        maxlength="2000"
      />
    </template>

    <button class="btn-primary submit" :loading="submitting" :disabled="!form.name.trim() || submitting" @click="submit">
      {{ isEdit ? '保存修改' : '把 TA 留在这里' }}
    </button>
    <text v-if="!isEdit" class="muted center">创建后可以再为 TA 克隆声音，听 TA 说话。</text>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { createCharacter, updateCharacter, getCharacter } from '../../api'
import { useCharacterStore } from '../../store/character'
import { toast } from '../../utils/request'

const relations = ['妈妈', '爸爸', '外婆', '外公', '奶奶', '爷爷', '伴侣', '朋友', '其他']
const editId = ref('')
const isEdit = computed(() => !!editId.value)
const submitting = ref(false)
const form = reactive({
  name: '',
  relation: '',
  call_me: '',
  description_mode: 'simple',
  simple_description: '',
  life_timeline: '',
  personality: ''
})

onLoad(async (q) => {
  if (!q.id) return
  editId.value = q.id
  uni.setNavigationBarTitle({ title: '编辑角色' })
  try {
    const c = await getCharacter(q.id)
    Object.keys(form).forEach((k) => { form[k] = c[k] ?? form[k] })
  } catch (e) {
    toast(e.message)
  }
})

async function submit() {
  submitting.value = true
  // 只提交当前模式的描述字段，另一模式置空，避免旧数据残留
  const payload = {
    name: form.name.trim(),
    relation: form.relation.trim() || null,
    call_me: form.call_me.trim() || null,
    description_mode: form.description_mode,
    simple_description: form.description_mode === 'simple' ? form.simple_description.trim() || null : null,
    life_timeline: form.description_mode === 'detailed' ? form.life_timeline.trim() || null : null,
    personality: form.description_mode === 'detailed' ? form.personality.trim() || null : null
  }
  try {
    if (isEdit.value) {
      await updateCharacter(editId.value, payload)
      toast('保存好啦', 'success')
      useCharacterStore().fetch(true)
      setTimeout(() => uni.navigateBack(), 600)
    } else {
      const created = await createCharacter(payload)
      useCharacterStore().fetch(true)
      uni.showModal({
        title: `${payload.name} 已经在这里了`,
        content: '要现在为 TA 克隆声音吗？有 TA 的录音或视频原声就可以。',
        confirmText: '去克隆',
        cancelText: '先聊聊',
        success: (res) => {
          if (res.confirm) {
            uni.redirectTo({ url: `/pages/character/voice?id=${created.id}&name=${encodeURIComponent(payload.name)}` })
          } else {
            uni.redirectTo({ url: `/pages/chat/index?id=${created.id}&name=${encodeURIComponent(payload.name)}` })
          }
        }
      })
    }
  } catch (e) {
    toast(e.message || '保存失败')
  } finally {
    submitting.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.intro { display: block; margin-bottom: 8rpx; }
.mt { margin-top: 20rpx; }
.mode-switch { display: flex; gap: 20rpx; }
.mode {
  flex: 1; background: #fff; border: 1rpx solid $hx-card-border; border-radius: 20rpx;
  padding: 26rpx; display: flex; flex-direction: column; gap: 6rpx;
}
.mode.active { border-color: $hx-terracotta; background: $hx-terracotta-soft; }
.mode-name { font-weight: 600; font-size: 31rpx; }
.tall { min-height: 300rpx; }
.submit { margin-top: 56rpx; }
.center { display: block; text-align: center; margin-top: 24rpx; }
</style>
