<template>
  <el-card>
    <div class="toolbar">
      <el-select v-model="layer" placeholder="层级" clearable style="width: 160px" @change="load">
        <el-option v-for="l in layers" :key="l" :label="l" :value="l" />
      </el-select>
      <el-input v-model="roleType" placeholder="角色类型 key" clearable style="width: 180px" @keyup.enter="load" />
      <el-button type="primary" @click="load">查询</el-button>
      <span class="muted">编辑 = 新建版本，发布后生效；可回滚到任意历史版本</span>
      <div class="spacer" />
      <el-button type="primary" @click="openEdit()">新建提示词</el-button>
    </div>

    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
    <el-table v-loading="loading" :data="items" border>
      <el-table-column prop="key" label="Key" min-width="180" />
      <el-table-column prop="name" label="名称" min-width="170" />
      <el-table-column prop="layer" label="层级" width="120" />
      <el-table-column prop="role_type_key" label="角色类型" width="120" />
      <el-table-column label="生效版本" width="110">
        <template #default="{ row }">{{ activeVersion(row) ? `v${activeVersion(row).version}` : '未发布' }}</template>
      </el-table-column>
      <el-table-column label="最新版本" width="110">
        <template #default="{ row }">{{ latestVersion(row) ? `v${latestVersion(row).version}` : '—' }}</template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="180" />
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">编辑（新版本）</el-button>
          <el-button link @click="openVersions(row)">版本历史</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑提示词（保存为新版本）' : '新建提示词'" width="720px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="Key" required>
          <el-input v-model="form.key" :disabled="!!form.id" placeholder="如 memorial/reply" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="form.name" :disabled="!!form.id" placeholder="如 纪念角色回复提示词" />
        </el-form-item>
        <el-form-item label="层级">
          <el-select v-model="form.layer" :disabled="!!form.id">
            <el-option v-for="l in layers" :key="l" :label="l" :value="l" />
          </el-select>
        </el-form-item>
        <el-form-item label="角色类型">
          <el-input v-model="form.role_type_key" :disabled="!!form.id" placeholder="memorial / tutor / companion" />
        </el-form-item>
        <el-form-item label="模板内容" required>
          <el-input
            v-model="form.content" type="textarea" :rows="12"
            placeholder="支持 Jinja 变量，如 {{ character_name }}、{{ call_me }}"
          />
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="form.changelog" placeholder="本次修改原因（进版本记录）" />
        </el-form-item>
        <el-form-item label="保存后发布">
          <el-switch v-model="form.publish" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="versionsVisible" title="版本历史" size="560px">
      <el-table :data="versions" border size="small">
        <el-table-column prop="version" label="版本" width="80">
          <template #default="{ row }">v{{ row.version }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.status === 'published' ? 'success' : 'info'">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="changelog" label="变更说明" min-width="150" />
        <el-table-column prop="created_at" label="时间" width="165" />
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button
              v-if="row.status !== 'published'" link type="success"
              @click="publishVersion(row)"
            >发布</el-button>
            <el-button
              v-if="currentPrompt && row.id !== currentPrompt.active_version_id"
              link type="primary" @click="rollback(row)"
            >回滚到此版</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-drawer>
  </el-card>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listPrompts, createPrompt, createPromptVersion, publishPromptVersion, rollbackPrompt
} from '../api/admin'

const layers = ['safety', 'role_type', 'instance', 'scene', 'memory']
const items = ref([])
const layer = ref('')
const roleType = ref('')
const loading = ref(false)
const loadError = ref('')

const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({
  id: null, key: '', name: '', layer: 'scene', role_type_key: 'memorial',
  content: '', changelog: '', publish: false
})

const versionsVisible = ref(false)
const currentPrompt = ref(null)
const versions = computed(() =>
  currentPrompt.value ? [...(currentPrompt.value.versions || [])].reverse() : []
)

const latestVersion = (row) => {
  const vs = row.versions || []
  return vs.length ? vs[vs.length - 1] : null
}
const activeVersion = (row) =>
  (row.versions || []).find((v) => v.id === row.active_version_id) || null

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const r = await listPrompts({ layer: layer.value, role_type_key: roleType.value })
    items.value = r.items
  } catch (e) {
    items.value = []
    loadError.value = `列表加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}
onMounted(load)

function openEdit(row) {
  if (row) {
    const latest = latestVersion(row)
    Object.assign(form, {
      id: row.id, key: row.key, name: row.name, layer: row.layer || 'scene',
      role_type_key: row.role_type_key || '',
      content: latest ? latest.content || '' : '', changelog: '', publish: false
    })
  } else {
    Object.assign(form, {
      id: null, key: '', name: '', layer: 'scene', role_type_key: 'memorial',
      content: '', changelog: '', publish: false
    })
  }
  dialogVisible.value = true
}

async function save() {
  if (!form.key || !form.name || !form.content) return ElMessage.warning('Key、名称、模板内容必填')
  saving.value = true
  try {
    if (form.id) {
      await createPromptVersion(form.id, {
        content: form.content, changelog: form.changelog, publish: form.publish
      })
    } else {
      await createPrompt({
        key: form.key, name: form.name, layer: form.layer,
        role_type_key: form.role_type_key || null,
        content: form.content, changelog: form.changelog, publish: form.publish
      })
    }
    ElMessage.success(form.publish ? '已保存并发布' : '已保存为草稿版本')
    dialogVisible.value = false
    load()
  } catch (_) { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}

function openVersions(row) {
  currentPrompt.value = row
  versionsVisible.value = true
}
async function publishVersion(row) {
  await ElMessageBox.confirm(`发布 v${row.version}？发布后立即对线上对话生效。`, '发布确认')
  await publishPromptVersion(currentPrompt.value.id, row.id)
  ElMessage.success('已发布')
  versionsVisible.value = false
  load()
}
async function rollback(row) {
  await ElMessageBox.confirm(`回滚到 v${row.version}？`, '回滚确认')
  await rollbackPrompt(currentPrompt.value.id, row.id)
  ElMessage.success('已回滚')
  versionsVisible.value = false
  load()
}
</script>
