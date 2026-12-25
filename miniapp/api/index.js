/**
 * API 对接层，已按后端实际实现对齐（2026-12 联调快照）：
 * - auth / characters / chat(conversations) / rope / membership / voice 见各段注释
 * - letters / privacy 后端尚无接口，保留约定路径，页面有本地降级
 * 页面层只依赖本文件导出的归一结果，后端字段变化只改这里。
 */
import { request, getToken } from '../utils/request'
import { BASE_URL, CHAT_STREAM } from '../utils/config'

/* ---------------- 账号 ---------------- */
// POST /api/auth/wechat-login { code, nickname?, avatar_url? } -> { token, user }
export const wechatLogin = (code, extra = {}) =>
  request({ url: '/api/auth/wechat-login', method: 'POST', data: { code, ...extra } })

/* ---------------- 角色 ---------------- */
// 字段：name / relation / call_me / description_mode(simple|detailed)
//       simple_description / life_timeline / personality；返回含 accompanied_days
export const listCharacters = () => request({ url: '/api/characters' })
export const getCharacter = (id) => request({ url: `/api/characters/${id}` })
export const createCharacter = (data) => request({ url: '/api/characters', method: 'POST', data })
export const updateCharacter = (id, data) =>
  request({ url: `/api/characters/${id}`, method: 'PUT', data })
export const deleteCharacter = (id) => request({ url: `/api/characters/${id}`, method: 'DELETE' })

/* ---------------- 对话 ----------------
 * 后端（app/api/chat.py）：
 *   POST /api/chat/conversations { character_id } -> { id, ... }
 *   GET  /api/chat/conversations?character_id= -> [会话...]（按最近活跃排序）
 *   GET  /api/chat/conversations/{id}/messages -> [{ id, role, content, content_type, audio_url, created_at }]
 *   POST /api/chat/conversations/{id}/messages { content, content_type?, audio_url? }
 *        -> { reply, mode: normal|care|blocked, user_message, assistant_message }
 *   POST /api/chat/conversations/{id}/messages/stream  SSE：
 *        event: meta  data: {"mode":...}
 *        event: delta data: {"content":"片段"}
 *        event: done  data: {"reply":"完整回复","mode":...}
 * 注意：后端无 client_msg_id 幂等，流式失败后回退非流式可能重复落一条用户消息，
 * 故仅在「连接未建立/HTTP 错误且未收到任何片段」时回退（此时后端大概率未处理）。
 */

/** 复用该角色最近的会话，没有才新建，避免每次进页面都建新会话 */
export async function openConversation(characterId) {
  const list = await request({ url: `/api/chat/conversations?character_id=${characterId}` })
  const arr = Array.isArray(list) ? list : list.items || []
  if (arr.length) return arr[0]
  return request({
    url: '/api/chat/conversations',
    method: 'POST',
    data: { character_id: characterId }
  })
}

export const normalizeMessage = (m, fallbackRole = 'assistant') => ({
  id: m.id || `local-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  role: m.role || fallbackRole,
  content: m.content || m.text || '',
  content_type: m.content_type || 'text',
  audio_url: m.audio_url || '',
  created_at: m.created_at || ''
})

export async function listMessages(conversationId) {
  const data = await request({ url: `/api/chat/conversations/${conversationId}/messages?limit=100` })
  const arr = Array.isArray(data) ? data : data.items || []
  return arr.map((m) => normalizeMessage(m))
}

/** 非流式发送，返回 { reply, mode } */
export async function sendMessage(conversationId, content, opts = {}) {
  const data = await request({
    url: `/api/chat/conversations/${conversationId}/messages`,
    method: 'POST',
    data: { content, content_type: opts.contentType || 'text', audio_url: opts.audioUrl || null },
    timeout: 120000
  })
  return { reply: data.reply || '', mode: data.mode || 'normal' }
}

/**
 * SSE 流式发送。微信小程序用 uni.request enableChunked + onChunkReceived 分片接收。
 * onDelta(text) 逐段回调；resolve({ reply, mode })。
 */
export function streamMessage(conversationId, content, onDelta, opts = {}) {
  if (!CHAT_STREAM) return sendMessage(conversationId, content, opts)
  return new Promise((resolve, reject) => {
    let full = ''
    let mode = 'normal'
    let buffer = ''
    let settled = false
    const fallback = () => sendMessage(conversationId, content, opts).then(resolve, reject)
    const task = uni.request({
      url: `${BASE_URL}/api/chat/conversations/${conversationId}/messages/stream`,
      method: 'POST',
      data: { content, content_type: opts.contentType || 'text', audio_url: opts.audioUrl || null },
      timeout: 120000,
      enableChunked: true,
      header: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {})
      },
      success: (res) => {
        if (settled) return
        settled = true
        if (res.statusCode >= 400) {
          if (!full) return fallback()
          return resolve({ reply: full, mode })
        }
        // 非 chunked 环境（如 H5）会一次性拿到完整 SSE 文本，补解析一遍
        if (typeof res.data === 'string' && res.data && !full) parseSse(res.data)
        resolve({ reply: full, mode })
      },
      fail: () => {
        if (settled) return
        settled = true
        if (full) return resolve({ reply: full, mode }) // 已收到内容，不重复发送
        fallback()
      }
    })

    function parseSse(text) {
      buffer += text
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop() || ''
      for (const block of blocks) {
        let event = ''
        let dataLine = ''
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim()
          else if (line.startsWith('data:')) dataLine += line.slice(5).trim()
        }
        if (!dataLine || dataLine === '[DONE]') continue
        try {
          const obj = JSON.parse(dataLine)
          if (obj.mode) mode = obj.mode
          if (event === 'delta' && obj.content) {
            full += obj.content
            onDelta(obj.content)
          } else if (event === 'done' && obj.reply && !full) {
            full = obj.reply
            onDelta(obj.reply)
          }
        } catch (_) { /* 忽略心跳/注释行 */ }
      }
    }

    if (task && task.onChunkReceived) {
      task.onChunkReceived((res) => parseSse(decodeUtf8(res.data)))
    }
  })
}

function decodeUtf8(buf) {
  try {
    return new TextDecoder('utf-8').decode(new Uint8Array(buf))
  } catch (_) {
    const bytes = new Uint8Array(buf)
    let s = ''
    for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i])
    try { return decodeURIComponent(escape(s)) } catch (e) { return s }
  }
}

/* ---------------- 绳结 ----------------
 * 后端（app/api/rope.py）：
 *   GET  /api/rope?month=YYYY-MM -> { items: [knot], total }
 *   POST /api/rope { mood?, note?, character_id?, is_special? }
 *        -> { knot, created, milestone, stats }（同日重复系结幂等）
 *   GET  /api/rope/stats -> { total_knots, current_streak, longest_streak, tied_today, ... }
 */
export async function listKnots(month) {
  const [data, stats] = await Promise.all([
    request({ url: `/api/rope?month=${month}&limit=100` }),
    ropeStats().catch(() => ({}))
  ])
  return {
    items: data.items || [],
    streak: stats.current_streak || 0,
    total: stats.total_knots ?? data.total ?? 0,
    milestone: stats.next_milestone || null
  }
}
export const createKnot = (data) => request({ url: '/api/rope', method: 'POST', data })
export const ropeStats = () => request({ url: '/api/rope/stats' })

/* ---------------- 会员 ----------------
 * 后端（app/api/membership.py）：
 *   GET  /api/membership/tiers -> { tiers: [{ tier, name, price_month_cents, price_year_cents, entitlements }] }
 *   GET  /api/membership/me -> { tier, tier_name, expires_at, entitlements, usage }
 *   POST /api/membership/orders { tier, period: month|year } -> { order, pay_params }
 *        无商户号时 pay_params.mock=true，调 POST /api/membership/mock-pay/{order_id} 模拟支付
 */
export const membershipMe = () => request({ url: '/api/membership/me' })
export const membershipTiers = () => request({ url: '/api/membership/tiers' })
export const createMembershipOrder = (tier, period = 'month') =>
  request({ url: '/api/membership/orders', method: 'POST', data: { tier, period } })
export const mockPay = (orderId) =>
  request({ url: `/api/membership/mock-pay/${orderId}`, method: 'POST' })

/* ---------------- 声音 ----------------
 * 后端（app/api/voice.py，router 由协调者挂载到 /api/voice）：
 *   POST /api/voice/upload-url { file_name } -> { upload_url, storage_ref, mock }
 *        未接 COS 时 upload_url=null、storage_ref 为 mock 引用（文件不真上传）；
 *        接 COS 后前端需按预签名 URL 直传文件再登记样本（TODO 联调）。
 *   POST /api/voice/samples { storage_ref, character_id, duration_seconds } -> 样本资产（质检）
 *   POST /api/voice/authorizations { subject_name, character_id, statement, agreed } -> 授权记录
 *   POST /api/voice/clones { sample_asset_id, authorization_id, character_id } -> 克隆资产
 *   GET  /api/voice/clones -> { items: [...] }（status: cloning|ready|failed）
 *   POST /api/voice/asr { storage_ref, duration_seconds } -> { text }
 *   POST /api/voice/tts { voice_asset_id, text, character_id } -> { playback_ref }
 *   GET  /api/voice/playback/{asset_id} -> { stream_url }（mock 时为 null，无真实音频）
 */

async function registerSample(filePath, { characterId, durationSeconds } = {}) {
  const fileName = (filePath || 'voice.mp3').split('/').pop()
  const up = await request({
    url: '/api/voice/upload-url',
    method: 'POST',
    data: { file_name: fileName, content_type: 'audio/mpeg' }
  })
  if (up.upload_url) {
    // TODO: COS 预签名直传（PUT 二进制），uni-app 需用文件系统读 ArrayBuffer 后 uni.request；
    // 当前后端未接 COS（upload_url 恒 null），此处仅留接入点。
    throw new Error('对象存储直传尚未联调')
  }
  return request({
    url: '/api/voice/samples',
    method: 'POST',
    data: {
      storage_ref: up.storage_ref,
      character_id: characterId || null,
      file_name: fileName,
      content_type: 'audio/mpeg',
      duration_seconds: durationSeconds || null
    }
  })
}

/** 完整克隆流程：登记样本 -> 授权声明 -> 发起克隆，返回克隆资产 */
export async function cloneVoice({ characterId, characterName, filePath, durationSeconds, statement }) {
  const sample = await registerSample(filePath, { characterId, durationSeconds })
  if (sample.status === 'qc_failed') {
    throw new Error('样本未通过质检，请换一段更清晰、更长的录音')
  }
  const auth = await request({
    url: '/api/voice/authorizations',
    method: 'POST',
    data: {
      subject_name: characterName,
      character_id: characterId,
      statement,
      agreed: true
    }
  })
  return request({
    url: '/api/voice/clones',
    method: 'POST',
    data: { sample_asset_id: sample.id, authorization_id: auth.id, character_id: characterId }
  })
}

export async function listClones(characterId) {
  const data = await request({ url: '/api/voice/clones' })
  const items = data.items || []
  return characterId ? items.filter((c) => c.character_id === characterId) : items
}

/** 该角色最新克隆状态：none | cloning | ready | failed，及资产 id */
export async function voiceCloneStatus(characterId) {
  const clones = await listClones(characterId)
  if (!clones.length) return { status: 'none', assetId: null }
  const latest = clones[0]
  return { status: latest.status, assetId: latest.id, error: latest.error_message || '' }
}

/** TTS：找该角色 ready 的克隆音色合成，返回可播放 URL（mock 时抛错说明） */
export async function synthesizeVoice(characterId, text) {
  const { status, assetId } = await voiceCloneStatus(characterId)
  if (status !== 'ready' || !assetId) throw new Error('尚未克隆声音，或克隆未完成')
  const tts = await request({
    url: '/api/voice/tts',
    method: 'POST',
    data: { voice_asset_id: assetId, text, character_id: characterId },
    timeout: 60000
  })
  const playback = await request({ url: tts.playback_ref })
  if (!playback.stream_url) {
    throw new Error(playback.note || '当前为 mock 模式，无真实音频')
  }
  return { audio_url: playback.stream_url }
}

/** 语音转文字（录音文件 -> 文本），供语音消息使用 */
export async function transcribeVoice(filePath, durationSeconds) {
  const fileName = (filePath || 'voice.mp3').split('/').pop()
  const up = await request({
    url: '/api/voice/upload-url',
    method: 'POST',
    data: { file_name: fileName, content_type: 'audio/mpeg' }
  })
  const r = await request({
    url: '/api/voice/asr',
    method: 'POST',
    data: { storage_ref: up.storage_ref, duration_seconds: durationSeconds || null },
    timeout: 60000
  })
  return { text: r.text || '', mock: !!r.mock }
}

/* ---------------- 写信 / 隐私（后端尚无接口，约定路径 + 页面本地降级）---------------- */
export const listLetters = (characterId) =>
  request({ url: `/api/letters${characterId ? `?character_id=${characterId}` : ''}` })
export const createLetter = (data) => request({ url: '/api/letters', method: 'POST', data })
export const privacySettings = () => request({ url: '/api/privacy/settings' })
export const updatePrivacySettings = (data) =>
  request({ url: '/api/privacy/settings', method: 'PUT', data })
export const exportMyData = () => request({ url: '/api/privacy/export', method: 'POST' })
export const deleteMyAccount = () => request({ url: '/api/privacy/account', method: 'DELETE' })
