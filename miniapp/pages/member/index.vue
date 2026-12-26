<template>
  <view class="page">
    <view class="card current">
      <text class="muted">当前身份</text>
      <text class="tier-name">{{ tierName(current.tier) }}</text>
      <text v-if="current.expires_at" class="muted">有效期至 {{ formatDate(current.expires_at) }}</text>
      <text v-if="loadError" class="muted">{{ loadError }}</text>
    </view>

    <view class="period-switch">
      <text class="chip" :class="{ active: period === 'month' }" @click="period = 'month'">按月</text>
      <text class="chip" :class="{ active: period === 'year' }" @click="period = 'year'">按年</text>
    </view>

    <view class="plans">
      <view
        v-for="p in plans" :key="p.tier"
        class="card plan" :class="{ selected: selected === p.tier, premium: p.tier === 'premium' }"
        @click="selected = p.tier"
      >
        <view class="plan-head">
          <text class="plan-name">{{ p.name }}</text>
          <text v-if="current.tier === p.tier" class="badge">当前</text>
        </view>
        <view class="price-row">
          <text class="price">¥{{ priceOf(p) }}</text>
          <text class="muted">/ {{ period === 'year' ? '年' : '月' }}</text>
        </view>
        <view class="benefits">
          <text v-for="b in benefitsOf(p)" :key="b" class="benefit">· {{ b }}</text>
        </view>
      </view>
    </view>

    <button
      class="btn-primary pay" :loading="paying"
      :disabled="!selected || selected === 'free' || paying" @click="pay"
    >
      {{ selected === 'free' ? '免费版无需开通' : `开通${tierName(selected)}` }}
    </button>
    <text class="muted center">支付即代表同意《会员服务协议》；会员为虚拟服务，开通后不支持退款。</text>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { membershipMe, membershipTiers, createMembershipOrder, mockPay } from '../../api'
import { toast } from '../../utils/request'
import { IS_H5 } from '../../utils/platform'

const TIERS = { free: '免费版', member: '会员', premium: '高级会员' }
const tierName = (t) => TIERS[t] || t

// 接口异常时的兜底展示（与后端 entitlement.TIERS 当前占位价格一致，以接口返回为准）
const FALLBACK_PLANS = [
  { tier: 'free', name: '免费', price_month_cents: 0, price_year_cents: 0, entitlements: { characters: 1, chat_monthly: 100, voice_clones: 1, voice_minutes_monthly: 10 } },
  { tier: 'member', name: '会员', price_month_cents: 1800, price_year_cents: 18000, entitlements: { characters: 3, chat_monthly: 1000, voice_clones: 3, voice_minutes_monthly: 120 } },
  { tier: 'premium', name: '高级会员', price_month_cents: 3800, price_year_cents: 38000, entitlements: { characters: 10, chat_monthly: 5000, voice_clones: 10, voice_minutes_monthly: 600 } }
]
const benefitsOf = (p) => {
  const e = p.entitlements || {}
  return [
    `${e.characters ?? '—'} 位角色`,
    `每月 ${e.chat_monthly ?? '—'} 条对话`,
    `${e.voice_clones ?? '—'} 个克隆音色`,
    `每月 ${e.voice_minutes_monthly ?? '—'} 分钟语音`
  ]
}

const current = ref({ tier: 'free', expires_at: null })
const plans = ref(FALLBACK_PLANS)
const selected = ref('member')
const period = ref('month')
const priceOf = (p) => {
  const cents = period.value === 'year' ? p.price_year_cents : p.price_month_cents
  return ((cents || 0) / 100).toFixed(cents % 100 ? 2 : 0)
}
const paying = ref(false)
const loadError = ref('')

const formatDate = (s) => String(s).slice(0, 10)

async function load() {
  loadError.value = ''
  try {
    const [me, tierData] = await Promise.all([membershipMe(), membershipTiers()])
    if (me) current.value = me
    const arr = tierData.tiers || tierData.items || []
    if (arr.length) plans.value = arr
  } catch (e) {
    loadError.value = `会员信息暂时加载不了（${e.message}），以下为参考权益。`
  }
}
onShow(load)

async function pay() {
  paying.value = true
  try {
    const { order, pay_params: params } = await createMembershipOrder(selected.value, period.value)
    if (params && params.mock) {
      // 未配置微信支付商户号：走后端 mock 支付落账（联调模式）
      await mockPay(order.id)
      toast('开通成功（mock 支付）', 'success')
      load()
      return
    }
    if (!params || !params.paySign) throw new Error('下单成功但未返回支付参数')
    // H5 无 uni.requestPayment（微信专有）：降级提示；本地联调走上面的 mock 支付
    if (IS_H5 || typeof uni.requestPayment !== 'function') {
      throw new Error('Web 版暂不支持微信支付，请在小程序内开通')
    }
    await new Promise((resolve, reject) => {
      uni.requestPayment({
        provider: 'wxpay',
        timeStamp: String(params.timeStamp || params.timestamp),
        nonceStr: params.nonceStr,
        package: params.package,
        signType: params.signType || 'RSA',
        paySign: params.paySign,
        success: resolve,
        fail: reject
      })
    })
    toast('开通成功，谢谢你', 'success')
    load()
  } catch (e) {
    if (e && /cancel/i.test(e.errMsg || '')) toast('已取消支付')
    else toast(e.message || '开通失败')
  } finally {
    paying.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../../uni.scss';
.current { display: flex; flex-direction: column; gap: 8rpx; margin-bottom: 28rpx; }
.tier-name { font-size: 44rpx; font-weight: 700; color: $hx-terracotta; }
.period-switch { display: flex; gap: 16rpx; margin-bottom: 24rpx; }
.plans { display: flex; flex-direction: column; gap: 24rpx; margin-bottom: 36rpx; }
.plan { border: 2rpx solid $hx-card-border; }
.plan.selected { border-color: $hx-terracotta; background: #fff; }
.plan-head { display: flex; justify-content: space-between; align-items: center; }
.plan-name { font-size: 34rpx; font-weight: 700; }
.badge { background: $hx-sage-soft; color: $hx-sage; font-size: 24rpx; padding: 4rpx 20rpx; border-radius: 999rpx; }
.price-row { display: flex; align-items: baseline; gap: 10rpx; margin: 16rpx 0; }
.price { font-size: 52rpx; font-weight: 700; }
.benefits { display: flex; flex-direction: column; gap: 8rpx; color: $hx-muted; font-size: 28rpx; }
.pay { margin-bottom: 24rpx; }
.center { display: block; text-align: center; }
</style>
