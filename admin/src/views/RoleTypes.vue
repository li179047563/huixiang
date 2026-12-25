<template>
  <el-card>
    <div class="toolbar">
      <span class="muted">角色类型是约束包：身份边界 / 模型 / 工具 / 流程 / 记忆 / 成本上限。MVP 内置 memorial。</span>
      <div class="spacer" />
      <el-button type="primary" @click="openEdit()">新建类型</el-button>
    </div>
    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
    <el-table v-loading="loading" :data="items" border>
      <el-table-column prop="key" label="Key" width="160" />
      <el-table-column prop="name" label="名称" width="180" />
      <el-table-column label="配置摘要" min-width="320">
        <template #default="{ row }"><span class="muted">{{ summarize(row) }}</span></template>
      </el-table-column>
      <el-table-column label="启用" width="90">
        <template #default="{ row }"><el-switch v-model="row.is_active" @change="toggle(row)" /></template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑角色类型' : '新建角色类型'" width="680px">
      <el-form :model="form" label-width="110px">
        <el-form-item label="Key" required>
          <el-input v-model="form.key" :disabled="!!form.id" placeholder="memorial / tutor / companion" />
        </el-form-item>
        <el-form-item label="名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="模型">
          <el-input v-model="config.model" placeholder="如 deepseek-chat / qwen-plus" />
        </el-form-item>
        <el-form-item label="提示词 Key">
          <el-input v-model="config.prompt_key" placeholder="如 memorial.system" />
        </el-form-item>
        <el-form-item label="流程 Key">
          <el-input v-model="config.flow_key" placeholder="如 memorial.chat" />
        </el-form-item>
        <el-form-item label="可用工具">
          <el-select v-model="config.tools" multiple allow-create filterable placeholder="回车添加工具名" style="width: 100%" />
        </el-form-item>
        <el-form-item label="每日消息上限">
          <el-input-number v-model="config.daily_message_limit" :min="0" />
          <span class="muted hint">0 表示不限</span>
        </el-form-item>
        <el-form-item label="启用"><el-switch v-model="form.is_active" /></el-form-item>
        <el-form-item label="完整配置 JSON">
          <el-input v-model="configJson" type="textarea" :rows="6" class="mono" @input="syncFromJson" />
          <span v-if="jsonError" class="json-error">{{ jsonError }}</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { listRoleTypes, saveRoleType } from '../api/admin'

const items = ref([])
const loading = ref(false)
const loadError = ref('')
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ id: null, key: '', name: '', is_active: true })
const config = reactive({ model: '', prompt_key: '', flow_key: '', tools: [], daily_message_limit: 0 })
const configJson = ref('{}')
const jsonError = ref('')

// 表单字段 <-> config_json 双向同步（后端 RoleType.config_json 为 JSON 文本）
watch(config, () => {
  configJson.value = JSON.stringify({ ...config }, null, 2)
  jsonError.value = ''
}, { deep: true })
function syncFromJson() {
  try {
    const obj = JSON.parse(configJson.value)
    Object.assign(config, { model: '', prompt_key: '', flow_key: '', tools: [], daily_message_limit: 0, ...obj })
    jsonError.value = ''
  } catch (e) {
    jsonError.value = `JSON 错误：${e.message}`
  }
}

function parseConfig(row) {
  if (!row) return {}
  if (row.config && typeof row.config === 'object') return row.config
  try { return JSON.parse(row.config_json || '{}') } catch (_) { return {} }
}
function summarize(row) {
  const c = parseConfig(row)
  return [c.model && `模型 ${c.model}`, c.prompt_key && `提示词 ${c.prompt_key}`, c.flow_key && `流程 ${c.flow_key}`]
    .filter(Boolean).join(' · ') || '未配置'
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    items.value = (await listRoleTypes()).items
  } catch (e) {
    items.value = []
    loadError.value = `列表加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}
onMounted(load)

function openEdit(row) {
  Object.assign(form, row ? { id: row.id, key: row.key, name: row.name, is_active: row.is_active } : { id: null, key: '', name: '', is_active: true })
  Object.assign(config, { model: '', prompt_key: '', flow_key: '', tools: [], daily_message_limit: 0, ...parseConfig(row) })
  dialogVisible.value = true
}
async function save() {
  if (!form.key || !form.name) return ElMessage.warning('Key 与名称必填')
  if (jsonError.value) return ElMessage.warning('配置 JSON 不合法')
  saving.value = true
  try {
    await saveRoleType({ ...form, config: { ...config }, config_json: JSON.stringify(config) })
    ElMessage.success('已保存')
    dialogVisible.value = false
    load()
  } catch (_) { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}
async function toggle(row) {
  try {
    await saveRoleType({ ...row })
  } catch (_) {
    row.is_active = !row.is_active
  }
}
// 后端无角色类型删除接口：下线类型请用上方「启用」开关停用
</script>

<style scoped>
.hint { margin-left: 10px; }
.mono :deep(textarea) { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px; }
.json-error { color: #f56c6c; font-size: 13px; }
</style>
