<template>
  <div>
    <el-card class="page-card">
      <template #header>订单</template>
      <div class="toolbar">
        <el-input v-model="keyword" placeholder="搜索订单号 / 用户 ID" clearable style="width: 240px" @keyup.enter="loadOrders" />
        <el-select v-model="tier" placeholder="会员档位" clearable style="width: 150px" @change="loadOrders">
          <el-option label="会员" value="member" />
          <el-option label="高级会员" value="premium" />
        </el-select>
        <el-select v-model="status" placeholder="订单状态" clearable style="width: 150px" @change="loadOrders">
          <el-option label="待支付" value="pending" />
          <el-option label="已支付" value="paid" />
          <el-option label="已退款" value="refunded" />
          <el-option label="已取消" value="cancelled" />
        </el-select>
        <el-button type="primary" @click="loadOrders">查询</el-button>
      </div>
      <el-alert v-if="orderError" type="warning" show-icon :closable="false" :title="orderError" class="page-card" />
      <el-table v-loading="orderLoading" :data="orders" border>
        <el-table-column prop="id" label="订单号" min-width="200" show-overflow-tooltip />
        <el-table-column prop="user_id" label="用户" min-width="160" show-overflow-tooltip />
        <el-table-column label="档位" width="120">
          <template #default="{ row }">{{ tierName(row.tier) }}</template>
        </el-table-column>
        <el-table-column label="金额" width="110">
          <template #default="{ row }">¥{{ ((row.amount_cents ?? 0) / 100).toFixed(2) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag :type="{ paid: 'success', pending: 'warning', refunded: 'info', cancelled: 'info' }[row.status]">
              {{ statusName(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="180" />
        <el-table-column prop="out_trade_no" label="商户订单号" min-width="200" show-overflow-tooltip />
      </el-table>
      <el-pagination
        v-model:current-page="page" v-model:page-size="pageSize" :total="total"
        layout="total, sizes, prev, pager, next" class="pager" @change="loadOrders"
      />
    </el-card>

    <el-card>
      <template #header>订阅</template>
      <el-table v-loading="subLoading" :data="subscriptions" border size="small">
        <el-table-column prop="nickname" label="昵称" width="140" />
        <el-table-column prop="user_id" label="用户" min-width="200" show-overflow-tooltip />
        <el-table-column label="档位" width="160">
          <template #default="{ row }">
            <el-select v-model="row.tier" size="small" @change="changeTier(row)">
              <el-option label="免费版" value="free" />
              <el-option label="会员" value="member" />
              <el-option label="高级会员" value="premium" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column prop="expires_at" label="到期时间" width="200" />
        <el-table-column label="生效中" width="90">
          <template #default="{ row }">{{ row.is_active ? '是' : '否' }}</template>
        </el-table-column>
      </el-table>
      <p class="muted">订单为只读（退款走支付渠道人工处理）；订阅档位可直接调整（客服补偿/纠错）。</p>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listOrders, listSubscriptions, updateSubscription } from '../api/admin'

const tierName = (t) => ({ free: '免费版', member: '会员', premium: '高级会员' }[t] || t)
const statusName = (s) => ({ pending: '待支付', paid: '已支付', refunded: '已退款', cancelled: '已取消' }[s] || s)

const orders = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const tier = ref('')
const status = ref('')
const orderLoading = ref(false)
const orderError = ref('')
const subscriptions = ref([])
const subLoading = ref(false)

async function loadOrders() {
  orderLoading.value = true
  orderError.value = ''
  try {
    const r = await listOrders({
      page: page.value, page_size: pageSize.value,
      user_id: keyword.value, tier: tier.value, status: status.value
    })
    orders.value = r.items
    total.value = r.total
  } catch (e) {
    orders.value = []
    orderError.value = `订单列表加载失败：${e.message}`
  } finally {
    orderLoading.value = false
  }
}
async function loadSubscriptions() {
  subLoading.value = true
  try {
    subscriptions.value = (await listSubscriptions({ page: 1, page_size: 50 })).items
  } catch (_) {
    subscriptions.value = []
  } finally {
    subLoading.value = false
  }
}
onMounted(() => { loadOrders(); loadSubscriptions() })

async function changeTier(row) {
  await ElMessageBox.confirm(
    `将用户 ${row.nickname || row.user_id} 的档位调整为「${tierName(row.tier)}」？`,
    '调整确认'
  ).catch(() => { loadSubscriptions(); throw new Error('cancelled') })
  await updateSubscription(row.id, { tier: row.tier })
  ElMessage.success('档位已调整')
  loadSubscriptions()
}
</script>

<style scoped>
.pager { margin-top: 16px; justify-content: flex-end; }
</style>
