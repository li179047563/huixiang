<template>
  <view class="page">
    <view class="card section">
      <text class="section-title">我们如何对待你的数据</text>
      <text class="body">
        你填写的角色信息、对话与绳结只用于为你提供陪伴服务，不会出售给第三方。
        角色的记忆与知识库仅在后台用于生成回复，不会在小程序里展示给任何人，包括你自己——
        这是为了让 TA 更像 TA，而不是一份档案。
      </text>
    </view>

    <view class="card section">
      <text class="section-title">隐私设置</text>
      <view class="row">
        <view class="row-meta">
          <text>允许用对话改进服务</text>
          <text class="muted">匿名化后用于优化回复质量</text>
        </view>
        <switch :checked="settings.improve_service" color="#C96F4A" @change="toggle('improve_service', $event)" />
      </view>
      <view class="row">
        <view class="row-meta">
          <text>纪念日提醒</text>
          <text class="muted">在特殊日子轻轻提醒你系绳结</text>
        </view>
        <switch :checked="settings.reminders" color="#C96F4A" @change="toggle('reminders', $event)" />
      </view>
    </view>

    <view class="card section">
      <text class="section-title">我的数据</text>
      <button class="btn-ghost" :loading="exporting" @click="exportData">导出我的数据</button>
      <button class="btn-ghost danger" @click="confirmDeleteAccount">注销账号并删除全部数据</button>
      <text class="muted">注销后角色、对话、绳结与声音样本将不可恢复。</text>
    </view>
  </view>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { privacySettings, updatePrivacySettings, exportMyData, deleteMyAccount } from '../../api'
import { useUserStore } from '../../store/user'
import { toast } from '../../utils/request'

const settings = reactive({ improve_service: false, reminders: true })
const exporting = ref(false)

onShow(async () => {
  // 先读本地缓存（接口未就绪时也能保持开关状态），再尝试与后端同步
  const local = uni.getStorageSync('hx_privacy')
  if (local) Object.assign(settings, local)
  try {
    const remote = await privacySettings()
    if (remote) Object.assign(settings, remote)
  } catch (_) { /* 接口未就绪：用本地设置 */ }
})

async function toggle(key, e) {
  settings[key] = e.detail.value
  uni.setStorageSync('hx_privacy', { ...settings })
  try {
    await updatePrivacySettings({ ...settings })
  } catch (_) {
    toast('已保存在本机，联网后同步')
  }
}

async function exportData() {
  exporting.value = true
  try {
    const r = await exportMyData()
    toast(r && r.message ? r.message : '导出申请已提交，将通过站内消息发送')
  } catch (e) {
    toast(e.message || '导出失败')
  } finally {
    exporting.value = false
  }
}

function confirmDeleteAccount() {
  uni.showModal({
    title: '注销账号？',
    content: '全部角色、对话、绳结与声音样本将被删除且不可恢复。',
    confirmText: '确认注销',
    confirmColor: '#c0392b',
    success: async (res) => {
      if (!res.confirm) return
      try {
        await deleteMyAccount()
        toast('账号已注销', 'success')
        useUserStore().logout()
      } catch (e) {
        toast(e.message || '注销失败')
      }
    }
  })
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.section { display: flex; flex-direction: column; gap: 24rpx; margin-bottom: 24rpx; }
.section-title { font-size: 33rpx; font-weight: 700; }
.body { line-height: 1.9; color: $hx-text; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 24rpx; }
.row-meta { display: flex; flex-direction: column; gap: 4rpx; }
.danger { color: #c0392b; }
</style>
