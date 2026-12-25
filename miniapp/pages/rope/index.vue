<template>
  <view class="page">
    <view class="head">
      <text class="title">绳结</text>
      <text class="muted">结绳记事。每天系一个结，把日子留住。</text>
    </view>

    <view class="card stats">
      <view class="stat"><text class="num">{{ streak }}</text><text class="muted">连续天数</text></view>
      <view class="divider" />
      <view class="stat"><text class="num">{{ total }}</text><text class="muted">累计绳结</text></view>
      <view class="divider" />
      <view class="stat"><text class="num">{{ todayDone ? '已系' : '未系' }}</text><text class="muted">今日</text></view>
    </view>

    <view class="card calendar">
      <view class="cal-head">
        <text class="nav" @click="shiftMonth(-1)">‹</text>
        <text class="cal-title">{{ year }} 年 {{ month }} 月</text>
        <text class="nav" @click="shiftMonth(1)">›</text>
      </view>
      <view class="week-row">
        <text v-for="w in ['日', '一', '二', '三', '四', '五', '六']" :key="w" class="week">{{ w }}</text>
      </view>
      <view class="day-grid">
        <view v-for="cell in cells" :key="cell.key" class="day" :class="{ empty: !cell.day }">
          <text v-if="cell.day" :class="{ today: cell.isToday }">{{ cell.day }}</text>
          <view v-if="cell.knot" class="knot-dot" :class="{ special: cell.knot.is_special }" />
        </view>
      </view>
      <text v-if="loadError" class="muted err">{{ loadError }}</text>
    </view>

    <view v-if="!todayDone" class="card tie">
      <text class="tie-title">系上今天的结</text>
      <view class="chip-row">
        <text
          v-for="m in moods" :key="m"
          class="chip" :class="{ active: mood === m }"
          @click="mood = mood === m ? '' : m"
        >{{ m }}</text>
      </view>
      <textarea v-model="note" class="field-textarea note" placeholder="今天想记下的一句话（可选）" maxlength="200" />
      <button class="btn-primary" :loading="submitting" :disabled="submitting" @click="tieKnot">
        系一个结
      </button>
    </view>
    <view v-else class="card tie done">
      <text>今天的结已经系好啦 🌿</text>
      <text v-if="todayKnot && todayKnot.note" class="muted">「{{ todayKnot.note }}」</text>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { listKnots, createKnot } from '../../api'
import { useUserStore } from '../../store/user'
import { toast } from '../../utils/request'

const now = new Date()
const year = ref(now.getFullYear())
const month = ref(now.getMonth() + 1)
const knots = ref([])
const streak = ref(0)
const total = ref(0)
const loadError = ref('')
const mood = ref('')
const note = ref('')
const submitting = ref(false)
const moods = ['想念', '平静', '开心', '难过', '感恩']

const pad = (n) => String(n).padStart(2, '0')
const todayStr = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
const monthStr = computed(() => `${year.value}-${pad(month.value)}`)
const knotByDate = computed(() => {
  const map = {}
  knots.value.forEach((k) => { map[k.knot_date] = k })
  return map
})
const todayKnot = computed(() => knotByDate.value[todayStr] || null)
const todayDone = computed(() => !!todayKnot.value)

const cells = computed(() => {
  const first = new Date(year.value, month.value - 1, 1)
  const daysInMonth = new Date(year.value, month.value, 0).getDate()
  const arr = []
  for (let i = 0; i < first.getDay(); i++) arr.push({ key: `e-${i}`, day: 0 })
  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = `${monthStr.value}-${pad(d)}`
    arr.push({ key: dateStr, day: d, isToday: dateStr === todayStr, knot: knotByDate.value[dateStr] })
  }
  return arr
})

async function load() {
  loadError.value = ''
  try {
    const r = await listKnots(monthStr.value)
    knots.value = r.items
    streak.value = r.streak
    total.value = r.total
  } catch (e) {
    // 接口异常时日历仍可看，系结会提示
    loadError.value = `绳结数据暂时加载不了（${e.message}）`
    knots.value = []
  }
}

function shiftMonth(delta) {
  const d = new Date(year.value, month.value - 1 + delta, 1)
  year.value = d.getFullYear()
  month.value = d.getMonth() + 1
  load()
}

async function tieKnot() {
  submitting.value = true
  try {
    const r = await createKnot({ mood: mood.value || undefined, note: note.value.trim() || undefined })
    const knot = r.knot || r
    if (!knots.value.some((k) => k.knot_date === knot.knot_date)) {
      knots.value = [...knots.value, knot]
    }
    if (r.stats) {
      streak.value = r.stats.current_streak ?? streak.value
      total.value = r.stats.total_knots ?? total.value
    }
    toast(r.milestone ? `第 ${r.milestone} 个结，念念不忘` : '结系好啦', 'success')
  } catch (e) {
    toast(e.message || '系结失败')
  } finally {
    submitting.value = false
  }
}

onShow(() => {
  if (useUserStore().guard()) load()
})
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.head { display: flex; flex-direction: column; gap: 8rpx; margin-bottom: 32rpx; }
.title { font-size: 44rpx; font-weight: 700; }
.stats { display: flex; align-items: center; margin-bottom: 24rpx; }
.stat { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 4rpx; }
.num { font-size: 44rpx; font-weight: 700; color: $hx-terracotta; }
.divider { width: 1rpx; height: 64rpx; background: $hx-card-border; }
.calendar { margin-bottom: 24rpx; }
.cal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20rpx; }
.cal-title { font-weight: 600; font-size: 32rpx; }
.nav { font-size: 44rpx; color: $hx-muted; padding: 0 24rpx; }
.week-row, .day-grid { display: flex; flex-wrap: wrap; }
.week, .day { width: 14.28%; text-align: center; }
.week { color: $hx-muted; font-size: 25rpx; margin-bottom: 12rpx; }
.day {
  height: 84rpx; display: flex; flex-direction: column; align-items: center; justify-content: center;
  font-size: 29rpx;
  .today { color: $hx-terracotta; font-weight: 700; }
}
.knot-dot { width: 14rpx; height: 14rpx; border-radius: 50%; background: $hx-sage; margin-top: 6rpx; }
.knot-dot.special { background: $hx-terracotta; }
.err { display: block; margin-top: 16rpx; }
.tie { display: flex; flex-direction: column; gap: 24rpx; }
.tie-title { font-weight: 600; font-size: 32rpx; }
.note { min-height: 140rpx; }
.done { align-items: center; text-align: center; }
</style>
