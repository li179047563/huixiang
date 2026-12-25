<template>
  <el-card>
    <div class="toolbar">
      <el-input v-model="keyword" placeholder="用户 ID" clearable style="width: 240px" @keyup.enter="load" />
      <el-select v-model="status" placeholder="状态" clearable style="width: 150px" @change="load">
        <el-option label="活跃" value="active" />
        <el-option label="已归档" value="archived" />
      </el-select>
      <span class="muted">观测为脱敏数据：不展示消息全文</span>
      <el-button type="primary" @click="load">查询</el-button>
    </div>

    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="page-card" />
    <el-table v-loading="loading" :data="items" border>
      <el-table-column prop="id" label="会话 ID" min-width="180" show-overflow-tooltip />
      <el-table-column prop="character_id" label="角色 ID" min-width="160" show-overflow-tooltip />
      <el-table-column prop="user_id" label="用户" min-width="150" show-overflow-tooltip />
      <el-table-column prop="turns" label="轮次" width="80" />
      <el-table-column prop="model" label="模型" width="150" />
      <el-table-column label="总耗时" width="110">
        <template #default="{ row }">{{ row.total_duration_ms != null ? `${row.total_duration_ms} ms` : '—' }}</template>
      </el-table-column>
      <el-table-column prop="mode" label="模式" width="100" />
      <el-table-column prop="last_message_at" label="最近活跃" width="180" />
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openDetail(row)">查看</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-model:current-page="page" v-model:page-size="pageSize" :total="total"
      layout="total, sizes, prev, pager, next" class="pager" @change="load"
    />

    <el-drawer v-model="drawerVisible" title="会话 Trace（脱敏）" size="640px">
      <el-table v-loading="detailLoading" :data="detailTraces" border size="small">
        <el-table-column prop="node_id" label="节点" min-width="140" />
        <el-table-column prop="node_type" label="类型" width="150" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column label="耗时" width="100">
          <template #default="{ row }">{{ row.duration_ms != null ? `${row.duration_ms} ms` : '—' }}</template>
        </el-table-column>
        <el-table-column prop="error" label="错误" min-width="160" show-overflow-tooltip />
      </el-table>
      <el-empty v-if="!detailTraces.length && !detailLoading" description="暂无 Trace" :image-size="60" />
    </el-drawer>
  </el-card>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listConversations, getConversation } from '../api/admin'

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const status = ref('')
const loading = ref(false)
const loadError = ref('')

const drawerVisible = ref(false)
const detailLoading = ref(false)
const detailTraces = ref([])

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const r = await listConversations({
      page: page.value, page_size: pageSize.value,
      user_id: keyword.value, status: status.value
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

async function openDetail(row) {
  drawerVisible.value = true
  detailLoading.value = true
  detailTraces.value = []
  try {
    const detail = await getConversation(row.id)
    detailTraces.value = detail.traces || []
  } catch (e) {
    ElMessage.warning(e.message)
  } finally {
    detailLoading.value = false
  }
}
</script>

<style scoped>
.pager { margin-top: 16px; justify-content: flex-end; }
.messages { display: flex; flex-direction: column; gap: 16px; }
.msg { max-width: 85%; }
.msg.user { align-self: flex-end; text-align: right; }
.msg-body {
  display: inline-block; text-align: left; padding: 10px 14px; border-radius: 8px;
  background: #f5f7fa; white-space: pre-wrap; word-break: break-all;
}
.msg.user .msg-body { background: #ecf5ff; }
.msg-meta { margin-bottom: 4px; }
</style>
