<template>
  <div>
    <el-card class="page-card">
      <template #header>
        <div class="card-head">
          <span>评测集</span>
          <div>
            <el-button size="small" @click="seedBuiltin">导入内置用例集</el-button>
            <el-button type="primary" size="small" @click="createVisible = true">新建评测集</el-button>
          </div>
        </div>
      </template>
      <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
      <el-table v-loading="setLoading" :data="sets" border>
        <el-table-column prop="name" label="名称" min-width="200" />
        <el-table-column prop="role_type_key" label="角色类型" width="140" />
        <el-table-column prop="case_count" label="用例数" width="100" />
        <el-table-column prop="description" label="说明" min-width="240" show-overflow-tooltip />
        <el-table-column prop="updated_at" label="更新时间" width="180" />
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" :loading="runningId === row.id" @click="run(row)">运行评测</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card>
      <template #header>评测记录</template>
      <el-table v-loading="runLoading" :data="runs" border size="small">
        <el-table-column prop="id" label="记录 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="suite_id" label="评测集 ID" min-width="180" show-overflow-tooltip />
        <el-table-column prop="model" label="模型" width="140" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="{ running: 'warning', done: 'success', failed: 'danger' }[row.status] || 'info'">
              {{ { running: '运行中', done: '完成', failed: '失败' }[row.status] || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="通过/总数" width="110">
          <template #default="{ row }">{{ row.passed ?? '—' }} / {{ row.total ?? '—' }}</template>
        </el-table-column>
        <el-table-column label="通过率" width="100">
          <template #default="{ row }">
            {{ row.pass_rate != null ? `${Math.round(row.pass_rate * 100)}%` : '—' }}
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="180" />
      </el-table>
      <el-button class="refresh" size="small" @click="loadRuns">刷新记录</el-button>
    </el-card>

    <el-dialog v-model="createVisible" title="新建评测集" width="560px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="名称" required><el-input v-model="form.name" placeholder="如 纪念角色基础共情评测" /></el-form-item>
        <el-form-item label="角色类型">
          <el-select v-model="form.role_type_key">
            <el-option label="纪念陪伴" value="memorial" />
            <el-option label="AI 教师" value="tutor" />
            <el-option label="陪伴聊天" value="companion" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="用例 JSON">
          <el-input
            v-model="form.cases" type="textarea" :rows="8" class="mono"
            placeholder='[{"input":"妈妈，我想你了","expect":"共情回应，不自称 AI"}]'
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listEvalSets, createEvalSet, seedBuiltinEval, listEvalRuns, runEvaluation } from '../api/admin'

const sets = ref([])
const runs = ref([])
const setLoading = ref(false)
const runLoading = ref(false)
const loadError = ref('')
const runningId = ref(null)
const createVisible = ref(false)
const form = reactive({ name: '', role_type_key: 'memorial', description: '', cases: '[]' })

async function loadSets() {
  setLoading.value = true
  loadError.value = ''
  try {
    sets.value = (await listEvalSets()).items
  } catch (e) {
    sets.value = []
    loadError.value = `评测集加载失败：${e.message}`
  } finally {
    setLoading.value = false
  }
}
async function loadRuns() {
  runLoading.value = true
  try {
    runs.value = (await listEvalRuns({ page: 1, page_size: 50 })).items
  } catch (_) {
    runs.value = []
  } finally {
    runLoading.value = false
  }
}
onMounted(() => { loadSets(); loadRuns() })

async function seedBuiltin() {
  await seedBuiltinEval()
  ElMessage.success('内置用例集已导入')
  loadSets()
}
async function run(row) {
  runningId.value = row.id
  try {
    await runEvaluation(row.id)
    ElMessage.success('评测已启动，稍后刷新记录查看结果')
    loadRuns()
  } catch (_) { /* 拦截器已提示 */ } finally {
    runningId.value = null
  }
}
async function create() {
  if (!form.name) return ElMessage.warning('名称必填')
  let cases
  try {
    cases = JSON.parse(form.cases || '[]')
  } catch (_) {
    return ElMessage.warning('用例 JSON 不合法')
  }
  await createEvalSet({ name: form.name, role_type_key: form.role_type_key, description: form.description, cases })
  ElMessage.success('评测集已创建')
  createVisible.value = false
  loadSets()
}
</script>

<style scoped>
.card-head { display: flex; justify-content: space-between; align-items: center; }
.refresh { margin-top: 14px; }
.mono :deep(textarea) { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px; }
</style>
