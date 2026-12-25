<template>
  <div>
    <el-alert
      v-if="loadError" type="warning" show-icon :closable="false" class="page-card"
      :title="`工作台数据加载失败：${loadError}（后端 /api/admin/dashboard 就绪后自动恢复）`"
    />
    <el-row :gutter="16">
      <el-col v-for="card in cards" :key="card.key" :span="6">
        <el-card class="page-card stat-card">
          <div class="muted">{{ card.label }}</div>
          <div class="stat-num">{{ stats[card.key] ?? '—' }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :span="14">
        <el-card class="page-card">
          <template #header>会员分布</template>
          <div ref="chartEl" class="chart" />
          <el-empty v-if="!trend.length" description="暂无数据" :image-size="60" />
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card class="page-card">
          <template #header>待处理事项</template>
          <el-table :data="todos" size="small">
            <el-table-column prop="label" label="事项" />
            <el-table-column prop="count" label="数量" width="80" />
            <el-table-column label="操作" width="90">
              <template #default="{ row }">
                <el-button link type="primary" @click="router.push(row.path)">去处理</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { getDashboard } from '../api/admin'

const router = useRouter()
const stats = ref({})
const trend = ref([])
const loadError = ref('')
const chartEl = ref(null)
let chart = null

const cards = [
  { key: 'users', label: '注册用户' },
  { key: 'characters', label: '角色总数' },
  { key: 'today_turns', label: '今日对话轮次' },
  { key: 'orders_today', label: '今日订单' }
]

const todos = computed(() => [
  { label: '待处理监管事件', count: stats.value.moderation_pending ?? '—', path: '/moderation' },
  { label: '今日监管拦截', count: stats.value.moderation_blocked_today ?? '—', path: '/moderation' },
  { label: '今日收入（元）', count: stats.value.revenue_today_cents != null ? (stats.value.revenue_today_cents / 100).toFixed(2) : '—', path: '/membership' }
])

function renderChart() {
  if (!chartEl.value || !trend.value.length) return
  if (!chart) chart = echarts.init(chartEl.value)
  chart.setOption({
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: trend.value.map((t) => t.date) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{ type: 'bar', data: trend.value.map((t) => t.count) }]
  })
}

onMounted(async () => {
  try {
    const data = await getDashboard()
    stats.value = data || {}
    const dist = data.membership_distribution || {}
    trend.value = [
      { date: '免费', count: dist.free || 0 },
      { date: '会员', count: dist.member || 0 },
      { date: '高级会员', count: dist.premium || 0 }
    ]
    await nextTick()
    renderChart()
  } catch (e) {
    loadError.value = e.message
  }
})
onBeforeUnmount(() => { if (chart) chart.dispose() })
</script>

<style scoped>
.stat-card .stat-num { font-size: 30px; font-weight: 600; margin-top: 8px; }
.chart { height: 300px; }
</style>
