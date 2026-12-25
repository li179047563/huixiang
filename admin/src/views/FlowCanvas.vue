<template>
  <el-row :gutter="16">
    <el-col :span="7">
      <el-card class="page-card">
        <template #header>
          <div class="card-head">
            <span>流程列表</span>
            <el-button type="primary" size="small" @click="openCreate">新建流程</el-button>
          </div>
        </template>
        <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
        <el-table v-loading="loading" :data="flows" border size="small" highlight-current-row @current-change="select">
          <el-table-column prop="key" label="Key" min-width="120" />
          <el-table-column prop="name" label="名称" min-width="120" />
          <el-table-column prop="version" label="版本" width="70" />
        </el-table>
        <el-empty v-if="!flows.length && !loading" description="暂无流程，可先新建或在右侧编辑示例 DSL" :image-size="60" />
      </el-card>
    </el-col>

    <el-col :span="17">
      <el-card class="page-card">
        <template #header>
          <div class="card-head">
            <span>流程画布{{ current ? `：${current.name || current.key}` : '' }}</span>
            <div>
              <el-button size="small" @click="validate">校验 DSL</el-button>
              <el-button size="small" @click="formatDsl">格式化</el-button>
              <el-button size="small" type="primary" :loading="saving" :disabled="!current" @click="save">保存 DSL</el-button>
            </div>
          </div>
        </template>

        <!--
          LogicFlow 画布占位：当前先以「节点列表 + DSL JSON 编辑」承载流程定义，
          DSL 结构与后端 flow_engine 一致：{ version, nodes: [{id,type,config}], edges: [[from,to]] }，
          节点类型：input_moderation / intent / memory_retrieve / knowledge_retrieve /
          llm_generate（config.prompt_ref 必填）/ tool_call / condition / output_moderation / memory_write。
          后续接入 @logicflow/core 时，在此容器挂载画布，DSL 与画布数据互转即可，接口不变。
        -->
        <div class="canvas-placeholder">
          <div v-if="nodes.length" class="node-flow">
            <template v-for="(n, i) in nodes" :key="n.id">
              <div class="node-box">
                <div class="node-type">{{ n.type }}</div>
                <div class="node-name">{{ n.id }}</div>
              </div>
              <div v-if="i < nodes.length - 1" class="node-arrow">→</div>
            </template>
          </div>
          <el-empty v-else description="DSL 中暂无节点（画布为 LogicFlow 占位区）" :image-size="60" />
        </div>

        <el-input
          v-model="dslText" type="textarea" :rows="16" class="dsl-editor"
          placeholder='{"nodes":[],"edges":[]}' @input="parseDsl"
        />
        <div class="dsl-foot">
          <span v-if="dslError" class="dsl-error">JSON 错误：{{ dslError }}</span>
          <span v-else class="muted">{{ nodes.length }} 个节点 · {{ edges.length }} 条边</span>
        </div>
      </el-card>
    </el-col>

    <el-dialog v-model="createVisible" title="新建流程" width="480px">
      <el-form :model="createForm" label-width="80px">
        <el-form-item label="Key" required><el-input v-model="createForm.key" placeholder="如 memorial.chat" /></el-form-item>
        <el-form-item label="名称" required><el-input v-model="createForm.name" placeholder="如 纪念对话流程" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="create">创建</el-button>
      </template>
    </el-dialog>
  </el-row>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listFlows, getFlow, saveFlow, createFlow, validateFlow } from '../api/admin'

const SAMPLE_DSL = {
  version: 1,
  nodes: [
    { id: 'moderate_in', type: 'input_moderation', config: {} },
    { id: 'intent', type: 'intent', config: {} },
    { id: 'memory', type: 'memory_retrieve', config: {} },
    { id: 'llm', type: 'llm_generate', config: { prompt_ref: 'prompt://memorial/reply' } },
    { id: 'moderate_out', type: 'output_moderation', config: {} },
    { id: 'memory_write', type: 'memory_write', config: {} }
  ],
  edges: [
    ['moderate_in', 'intent'],
    ['intent', 'memory'],
    ['memory', 'llm'],
    ['llm', 'moderate_out'],
    ['moderate_out', 'memory_write']
  ]
}

const flows = ref([])
const current = ref(null)
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const dslText = ref(JSON.stringify(SAMPLE_DSL, null, 2))
const dslError = ref('')
const createVisible = ref(false)
const createForm = reactive({ key: '', name: '' })

const parsed = computed(() => {
  try { return JSON.parse(dslText.value) } catch (_) { return null }
})
const nodes = computed(() => (parsed.value && parsed.value.nodes) || [])
const edges = computed(() => (parsed.value && parsed.value.edges) || [])

function parseDsl() {
  try {
    JSON.parse(dslText.value)
    dslError.value = ''
  } catch (e) {
    dslError.value = e.message
  }
}
function formatDsl() {
  if (!parsed.value) return ElMessage.warning('JSON 不合法，无法格式化')
  dslText.value = JSON.stringify(parsed.value, null, 2)
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    flows.value = (await listFlows()).items
  } catch (e) {
    flows.value = []
    loadError.value = `流程列表加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function select(row) {
  if (!row) return
  current.value = row
  try {
    const detail = await getFlow(row.key)
    const dsl = detail.dsl || detail.definition || detail
    dslText.value = typeof dsl === 'string' ? dsl : JSON.stringify(dsl, null, 2)
    parseDsl()
  } catch (e) {
    ElMessage.warning(`流程详情加载失败：${e.message}`)
  }
}

async function validate() {
  if (!parsed.value) return ElMessage.warning('DSL 不是合法 JSON')
  try {
    const r = await validateFlow(parsed.value)
    if (r.valid) {
      ElMessage.success(`校验通过${r.warnings && r.warnings.length ? `（警告：${r.warnings.join('；')}）` : ''}`)
    } else {
      ElMessage.error(`校验不通过：${(r.errors || []).join('；')}`)
    }
  } catch (e) {
    ElMessage.warning(e.message)
  }
}

async function save() {
  if (!parsed.value) return ElMessage.warning('DSL 不是合法 JSON')
  saving.value = true
  try {
    const r = await saveFlow(current.value.key, { name: current.value.name, dsl: parsed.value, publish: true })
    if (r.validation && !r.validation.valid) {
      ElMessage.warning(`已保存，但校验未通过：${(r.validation.errors || []).join('；')}`)
    }
    ElMessage.success('流程已保存')
    load()
  } catch (_) { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}

function openCreate() {
  createForm.key = ''
  createForm.name = ''
  createVisible.value = true
}
async function create() {
  if (!createForm.key || !createForm.name) return ElMessage.warning('Key 与名称必填')
  await createFlow({ ...createForm, dsl: SAMPLE_DSL, publish: true })
  ElMessage.success('流程已创建')
  createVisible.value = false
  load()
}
</script>

<style scoped>
.card-head { display: flex; justify-content: space-between; align-items: center; }
.canvas-placeholder {
  border: 1px dashed #dcdfe6; border-radius: 6px; background: #fafafa;
  padding: 24px 16px; margin-bottom: 16px; overflow-x: auto;
}
.node-flow { display: flex; align-items: center; gap: 8px; min-width: max-content; }
.node-box {
  background: #fff; border: 1px solid #dcdfe6; border-radius: 6px;
  padding: 10px 16px; text-align: center; min-width: 110px;
}
.node-type { font-size: 12px; color: #909399; }
.node-name { font-weight: 600; margin-top: 2px; }
.node-arrow { color: #c0c4cc; font-size: 18px; }
.dsl-editor :deep(textarea) { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px; }
.dsl-foot { margin-top: 8px; }
.dsl-error { color: #f56c6c; font-size: 13px; }
</style>
