/**
 * B 端 API，已按后端 app/api/admin.py 实际实现对齐（/api/admin/*，X-Admin-Token 鉴权）。
 * 列表接口后端用 limit/offset 分页；本层接受 page/page_size 并转换。
 * 页面层只依赖本文件，后端字段变化只改这里。
 */
import request, { normalizeList } from './request'

function toLimitOffset(params = {}) {
  const { page, page_size, ...rest } = params
  if (page && page_size) {
    rest.limit = page_size
    rest.offset = (page - 1) * page_size
  }
  return rest
}
const list = (url) => async (params = {}) =>
  normalizeList(await request.get(url, { params: toLimitOffset(params), silent: true }))
const get = (url) => (params = {}) => request.get(url, { params, silent: true })

/* 工作台：GET /dashboard -> { users, characters, today_turns, moderation_pending,
 * membership_distribution: {free,member,premium}, orders_today, revenue_today_cents } */
export const getDashboard = get('/api/admin/dashboard')

/* 提示词注册中心：模板含 versions[] 与 active_version_id；无模板删除接口。
 * 新建可带 content 直接建首版；编辑 = 新建版本；发布/回滚按版本操作。 */
export const listPrompts = list('/api/admin/prompts')
export const createPrompt = (data) => request.post('/api/admin/prompts', data)
export const createPromptVersion = (id, data) =>
  request.post(`/api/admin/prompts/${id}/versions`, data)
export const publishPromptVersion = (id, versionId) =>
  request.post(`/api/admin/prompts/${id}/versions/${versionId}/publish`)
export const rollbackPrompt = (id, versionId) =>
  request.post(`/api/admin/prompts/${id}/rollback`, { version_id: versionId })

/* 流程画布：workflows，DSL { version, nodes:[{id,type,config}], edges:[[from,to]] } */
export const listFlows = list('/api/admin/workflows')
export const getFlow = (key) =>
  request.get(`/api/admin/workflows/${encodeURIComponent(key)}`, { silent: true })
export const saveFlow = (key, data) =>
  request.put(`/api/admin/workflows/${encodeURIComponent(key)}`, data)
export const createFlow = (data) => request.post('/api/admin/workflows', data)
export const validateFlow = (dsl) =>
  request.post('/api/admin/workflows/validate', { dsl }, { silent: true })

/* 对话观测（脱敏：只有轮次/模型/成本/耗时与 traces，无消息全文） */
export const listConversations = list('/api/admin/conversations')
export const getConversation = (id) =>
  request.get(`/api/admin/conversations/${id}`, { silent: true })

/* 内容监管：moderation_events，处理动作 approve/block/escalate。
 * 后端无「规则」CRUD，规则由 kernel.moderation 内置，本页只做事件处理。 */
export const listModerationEvents = list('/api/admin/moderation/events')
export const handleModerationEvent = (id, action, note) =>
  request.post(`/api/admin/moderation/events/${id}/action`, { action, note, operator: 'admin' })

/* 角色类型（约束包 config_json）；无删除接口，停用走 is_active */
export const listRoleTypes = list('/api/admin/role-types')
export const saveRoleType = (data) =>
  data.id
    ? request.put(`/api/admin/role-types/${data.id}`, data)
    : request.post('/api/admin/role-types', data)

/* 会员与订单：orders 只读（无退款接口，退款走支付渠道/人工）；
 * subscriptions 可 PATCH 调整档位/到期 */
export const listOrders = list('/api/admin/orders')
export const listSubscriptions = list('/api/admin/subscriptions')
export const updateSubscription = (id, data) =>
  request.patch(`/api/admin/subscriptions/${id}`, data)

/* 评测中心：eval suites/runs；可一键种子内置用例 */
export const listEvalSets = list('/api/admin/eval/suites')
export const createEvalSet = (data) => request.post('/api/admin/eval/suites', data)
export const seedBuiltinEval = () => request.post('/api/admin/eval/suites/seed-builtin')
export const listEvalRuns = list('/api/admin/eval/runs')
export const runEvaluation = (suiteId) =>
  request.post(`/api/admin/eval/suites/${suiteId}/runs`, {})

/* 系统设置：GET -> { settings: {...}, feature_flags }；PUT { settings: {...} } */
export const getSettings = get('/api/admin/settings')
export const saveSettings = (settings) => request.put('/api/admin/settings', { settings })
