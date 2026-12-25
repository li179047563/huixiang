<template>
  <el-card>
    <div class="toolbar">
      <el-select v-model="status" placeholder="状态" clearable style="width: 150px" @change="load">
        <el-option label="待处理" value="pending" />
        <el-option label="已通过" value="approved" />
        <el-option label="已拦截" value="blocked" />
        <el-option label="已转人工" value="escalated" />
      </el-select>
      <el-select v-model="source" placeholder="来源" clearable style="width: 150px" @change="load">
        <el-option label="用户输入" value="input" />
        <el-option label="模型输出" value="output" />
      </el-select>
      <el-input v-model="category" placeholder="类别，如 crisis" clearable style="width: 180px" @keyup.enter="load" />
      <el-button type="primary" @click="load">查询</el-button>
      <span class="muted">命中片段为脱敏展示；监管规则由后端 kernel 内置</span>
    </div>

    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
    <el-table v-loading="loading" :data="items" border>
      <el-table-column label="来源" width="100">
        <template #default="{ row }">{{ row.source === 'input' ? '用户输入' : '模型输出' }}</template>
      </el-table-column>
      <el-table-column prop="category" label="类别" width="140" />
      <el-table-column prop="severity" label="严重度" width="100" />
      <el-table-column prop="action" label="引擎动作" width="130" />
      <el-table-column prop="excerpt_masked" label="命中片段（脱敏）" min-width="220" show-overflow-tooltip />
      <el-table-column prop="reason" label="原因" min-width="180" show-overflow-tooltip />
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="{ pending: 'danger', approved: 'success', blocked: 'info', escalated: 'warning' }[row.status]">
            {{ statusName(row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="handler" label="处理人" width="100" />
      <el-table-column prop="created_at" label="时间" width="180" />
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <template v-if="row.status === 'pending' || row.status === 'escalated'">
            <el-button link type="primary" @click="handle(row, 'approve')">通过</el-button>
            <el-button link type="danger" @click="handle(row, 'block')">拦截</el-button>
            <el-button v-if="row.status === 'pending'" link @click="handle(row, 'escalate')">转人工</el-button>
          </template>
          <span v-else class="muted">—</span>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-model:current-page="page" v-model:page-size="pageSize" :total="total"
      layout="total, sizes, prev, pager, next" class="pager" @change="load"
    />
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listModerationEvents, handleModerationEvent } from '../api/admin'

const statusName = (s) =>
  ({ pending: '待处理', approved: '已通过', blocked: '已拦截', escalated: '已转人工' }[s] || s)

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const status = ref('pending')
const source = ref('')
const category = ref('')
const loading = ref(false)
const loadError = ref('')

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const r = await listModerationEvents({
      page: page.value, page_size: pageSize.value,
      status: status.value, source: source.value, category: category.value
    })
    items.value = r.items
    total.value = r.total
  } catch (e) {
    items.value = []
    loadError.value = `列表加载失败：${e.message}`
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function handle(row, action) {
  const label = { approve: '通过', block: '拦截', escalate: '转人工' }[action]
  const { value: note } = await ElMessageBox.prompt(`确认${label}该事件？可填写处理备注`, '处理确认', {
    inputPlaceholder: '备注（可选）'
  }).catch(() => ({ value: null }))
  if (note === null) return
  await handleModerationEvent(row.id, action, note || undefined)
  ElMessage.success('已处理')
  load()
}
</script>

<style scoped>
.pager { margin-top: 16px; justify-content: flex-end; }
</style>
