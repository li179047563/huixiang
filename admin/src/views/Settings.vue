<template>
  <el-card>
    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
    <el-form v-loading="loading" :model="form" label-width="200px" class="settings-form">
      <el-divider content-position="left">模型</el-divider>
      <el-form-item label="默认模型">
        <el-input v-model="form.default_model" placeholder="如 deepseek-chat" />
      </el-form-item>
      <el-divider content-position="left">功能开关</el-divider>
      <el-form-item label="开放注册">
        <el-switch v-model="form.registration_open" />
      </el-form-item>
      <el-form-item label="内容监管">
        <el-switch v-model="form.moderation_enabled" />
      </el-form-item>
      <el-form-item label="实时语音（预留）">
        <el-switch v-model="form.realtime_voice" />
        <span class="muted hint">架构预留，后续版本实现</span>
      </el-form-item>
      <el-form-item label="实时视频（预留）">
        <el-switch v-model="form.realtime_video" />
        <span class="muted hint">与实时语音为两个独立接口</span>
      </el-form-item>
      <el-form-item label="维护模式">
        <el-switch v-model="form.maintenance_mode" />
        <span class="muted hint">开启后 C 端提示维护中</span>
      </el-form-item>

      <el-form-item>
        <el-button type="primary" :loading="saving" @click="save">保存设置</el-button>
        <el-button @click="load">重新加载</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getSettings, saveSettings } from '../api/admin'

// 与后端 DEFAULT_SETTINGS 对齐
const DEFAULTS = {
  default_model: 'mock',
  realtime_voice: false,
  realtime_video: false,
  registration_open: true,
  moderation_enabled: true,
  maintenance_mode: false
}
const form = reactive({ ...DEFAULTS })
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await getSettings()
    // 兼容 { settings: {...} } 与平铺两种返回
    Object.assign(form, DEFAULTS, data.settings || data)
  } catch (e) {
    loadError.value = `设置加载失败：${e.message}，当前为前端默认值，保存前请确认后端已就绪。`
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function save() {
  saving.value = true
  try {
    await saveSettings({ ...form })
    ElMessage.success('设置已保存')
  } catch (_) { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.settings-form { max-width: 760px; }
.hint { margin-left: 12px; }
</style>
