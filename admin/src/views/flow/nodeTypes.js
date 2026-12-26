/**
 * 流程画布节点类型定义（与后端 backend/app/kernel/flow_engine.py 的 NODE_TYPES 对齐）。
 *
 * 后端 DSL 只持久化 { id, type, config }，节点坐标/显示名由画布写入 config._ui
 * （运行时 handler 忽略未知 config 键）。各 config 字段是否已被后端 handler 读取，
 * 在配置抽屉里以「后端生效 / 预留」标注，避免运营误以为改了就生效：
 *   - 生效：memory/knowledge_retrieve.limit、llm_generate.prompt_ref、tool_call.tools
 *   - 预留：其余字段后端暂未读取，仅随 DSL 保存，供后续 handler 接入。
 */

export const NODE_GROUPS = [
  { key: 'guard', label: '审核与控制' },
  { key: 'understand', label: '理解与检索' },
  { key: 'generate', label: '生成与写入' }
]

export const NODE_DEFS = [
  {
    type: 'input_moderation', label: '输入审核', glyph: '审', icon: 'Filter',
    group: 'guard', color: '#b45309', bg: '#fef3c7',
    desc: '危机信号切关怀模式，违规输入直接拦截',
    defaultConfig: () => ({ on_crisis: 'care_mode', on_violation: 'block' })
  },
  {
    type: 'intent', label: '意图识别', glyph: '意', icon: 'Aim',
    group: 'understand', color: '#0369a1', bg: '#e0f2fe',
    desc: '识别意图与情绪（后端当前为关键词分类 mock）',
    defaultConfig: () => ({})
  },
  {
    type: 'memory_retrieve', label: '记忆检索', glyph: '记', icon: 'Collection',
    group: 'understand', color: '#0f766e', bg: '#ccfbf1',
    desc: '按当前输入检索角色长期记忆并注入上下文',
    defaultConfig: () => ({ limit: 5 })
  },
  {
    type: 'knowledge_retrieve', label: '知识检索', glyph: '知', icon: 'Reading',
    group: 'understand', color: '#15803d', bg: '#dcfce7',
    desc: '检索角色知识库片段并注入上下文',
    defaultConfig: () => ({ limit: 5 })
  },
  {
    type: 'condition', label: '条件分支', glyph: '支', icon: 'Share',
    group: 'guard', color: '#a16207', bg: '#fef9c3',
    desc: '按 mode 分支：正常生成 / 关怀模式 / 拦截',
    defaultConfig: () => ({
      care_on_crisis: true,
      block_on_violation: true,
      branches: [
        { name: 'normal_generate', label: '正常生成', condition: "mode == 'normal'", target: '' },
        { name: 'care_mode', label: '关怀模式', condition: "mode == 'care'", target: '' },
        { name: 'blocked', label: '拦截', condition: "mode == 'blocked'", target: '' }
      ]
    })
  },
  {
    type: 'llm_generate', label: 'LLM 生成', glyph: '生', icon: 'ChatDotRound',
    group: 'generate', color: '#6d28d9', bg: '#ede9fe',
    desc: '以 prompt:// 引用提示词模板生成回复',
    defaultConfig: () => ({ prompt_ref: 'prompt://memorial/reply' })
  },
  {
    type: 'tool_call', label: '工具调用', glyph: '工', icon: 'Tools',
    group: 'generate', color: '#be185d', bg: '#fce7f3',
    desc: '调用已启用工具（后端当前为 mock，未真实接入）',
    defaultConfig: () => ({ tools: [] })
  },
  {
    type: 'output_moderation', label: '输出审核', glyph: '核', icon: 'CircleCheck',
    group: 'guard', color: '#b45309', bg: '#ffedd5',
    desc: '身份披露与危险内容检查，必要时改写/拦截',
    defaultConfig: () => ({ on_identity_claim: 'rewrite', on_danger: 'block' })
  },
  {
    type: 'memory_write', label: '记忆写入', glyph: '写', icon: 'EditPen',
    group: 'generate', color: '#334155', bg: '#e2e8f0',
    desc: '把本轮对话沉淀为记忆候选（关怀/拦截轮次跳过）',
    defaultConfig: () => ({})
  }
]

export const NODE_DEF_MAP = Object.fromEntries(NODE_DEFS.map((d) => [d.type, d]))
export const nodeLabel = (type) => (NODE_DEF_MAP[type] ? NODE_DEF_MAP[type].label : type)

/** 节点卡片副标题：一眼看到关键配置。 */
export function configSummary(type, config = {}) {
  switch (type) {
    case 'llm_generate':
      return config.prompt_ref || '未配置 prompt_ref'
    case 'memory_retrieve':
    case 'knowledge_retrieve':
      return `limit = ${config.limit ?? 5}`
    case 'tool_call':
      return (config.tools && config.tools.length) ? config.tools.join('、') : '未启用工具'
    case 'condition': {
      const n = (config.branches || []).filter((b) => b.target).length
      return n ? `${n} 条分支已连线` : '按 mode 分支'
    }
    case 'input_moderation':
      return '危机→关怀 · 违规→拦截'
    case 'output_moderation':
      return '身份披露 / 危险内容'
    case 'intent':
      return '意图 + 情绪分类'
    case 'memory_write':
      return '沉淀记忆候选'
    default:
      return ''
  }
}

/**
 * 提示词模板可用变量：与后端 prompt_registry.character_variables() 一一对应。
 * 后端渲染用 Jinja StrictUndefined，未知变量运行时会直接报错，故编辑器里标红拦截。
 */
export const PROMPT_VARIABLES = [
  { name: 'character_name', label: '角色名', sample: '外婆' },
  { name: 'relation', label: '与用户关系', sample: '外婆' },
  { name: 'call_me', label: '对用户的称呼', sample: '小宝' },
  { name: 'description', label: '生平与描述', sample: '（家人提供的生平描述）' },
  { name: 'personality', label: '性格与口头禅', sample: '温和、爱念叨吃饭' },
  { name: 'life_timeline', label: '人生时间线', sample: '（人生时间线）' },
  { name: 'role_type_key', label: '角色类型 key', sample: 'memorial' },
  { name: 'scene', label: '当前场景', sample: '日常陪伴聊天' },
  { name: 'memory_context', label: '检索到的记忆', sample: '（暂无相关记忆）' },
  { name: 'knowledge_context', label: '检索到的知识片段', sample: '（暂无相关知识）' }
]
export const PROMPT_VARIABLE_NAMES = PROMPT_VARIABLES.map((v) => v.name)

/**
 * tool_call 候选工具。后端暂无工具注册表接口、handler 为 mock（tools 非空也只回占位结果），
 * 这里给常用候选 + 允许自定义输入，保存进 config.tools 供后续接入。
 */
export const TOOL_OPTIONS = [
  { value: 'web_search', label: '联网搜索 web_search' },
  { value: 'weather_query', label: '天气查询 weather_query' },
  { value: 'calendar_reminder', label: '日历提醒 calendar_reminder' },
  { value: 'knowledge_search', label: '知识检索 knowledge_search' },
  { value: 'image_generation', label: '图片生成 image_generation' },
  { value: 'voice_synthesis', label: '语音合成 voice_synthesis' }
]

export const INTENT_OPTIONS = [
  { value: 'crisis', label: 'crisis 危机' },
  { value: 'grief', label: 'grief 思念悲伤' },
  { value: 'memory_recall', label: 'memory_recall 回忆往事' },
  { value: 'greeting', label: 'greeting 问候' },
  { value: 'question', label: 'question 提问' },
  { value: 'daily_chat', label: 'daily_chat 日常闲聊' }
]

export const CONDITION_FIELD_OPTIONS = [
  { value: 'mode', label: 'mode 运行模式', values: ['normal', 'care', 'blocked'] },
  { value: 'intent', label: 'intent 意图', values: INTENT_OPTIONS.map((o) => o.value) },
  { value: 'emotion', label: 'emotion 情绪', values: ['calm', 'grieving', 'distressed'] }
]
