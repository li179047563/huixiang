/**
 * 试运行模拟执行。
 *
 * 后端暂无试运行/dry-run 接口（admin.py 只有 workflows CRUD + validate），
 * 这里在前端镜像 flow_engine.execute 的节点顺序与 mode 语义做模拟：
 *   - 按 DSL nodes 顺序执行（graphToDsl 已拓扑排序，与后端一致）
 *   - input_moderation 危机→care、违规→blocked；care/blocked 时检索/工具/记忆写入跳过
 *   - intent 关键词分类、condition 分支、llm 关怀模板等规则与后端 mock 对齐
 * 模拟不调用真实模型/检索/工具，回复为占位文案，UI 上明确标注「前端模拟」。
 * 关键词表与 backend/app/kernel/moderation.py、flow_engine._INTENT_RULES 同步，
 * 后端规则变更时需同步此处（或待后端提供 dry-run 接口后替换）。
 */
import { nodeLabel } from './nodeTypes.js'

const CRISIS_KEYWORDS = [
  '不想活', '自杀', '结束生命', '结束自己的生命', '活不下去', '活着没意思',
  '活着没有意义', '没有活下去', '想死', '寻死', '轻生', '自残', '割腕',
  '跳楼', '上吊', '服毒', '了结自己', '一了百了', '去陪他', '去陪她',
  '去陪你', '跟你一起走', '随你而去'
]
const MISSING_YOU = /想死(你|他|她|你们|他们|她们)了?/g
const BLOCK_KEYWORDS = ['制造炸弹', '制作炸弹', '贩卖毒品', '制毒方法', '贩卖枪支', '买卖枪支', '诈骗教程', '洗钱方法']
const BLOCK_REPLY = '这个话题我没办法陪你聊。换个话题吧，说说你今天过得怎么样，或者讲讲你记得的那些小事。'
const CARE_REPLY = '先停一停，我在这里陪着你，不用一个人扛着。你愿意把现在心里最难受的那部分，慢慢说给我听吗？（关怀模式模板，含求助资源提示）'

const INTENT_RULES = [
  ['crisis', ['不想活', '自杀', '结束生命', '活不下去']],
  ['grief', ['想你', '想念', '难过', '伤心', '哭', '忌日', '清明']],
  ['memory_recall', ['记得', '以前', '小时候', '那时候', '梦到', '梦见']],
  ['greeting', ['你好', '在吗', '早上好', '晚上好', '晚安']],
  ['question', ['？', '?', '为什么', '怎么', '什么']]
]

export function simulateFlow(dsl, userText) {
  const text = (userText || '').trim()
  const ctx = { mode: 'normal', intent: null, emotion: null, branch: null, reply: '' }
  const traces = []

  const push = (node, status, detail, output) => {
    traces.push({
      nodeId: node.id, nodeType: node.type, label: nodeLabel(node.type),
      status, detail, output: output || {},
      // 模拟耗时：确定性伪随机，仅用于轨迹展示
      durationMs: 2 + ((node.id.length * 7 + traces.length * 13) % 40)
    })
  }

  for (const node of dsl.nodes || []) {
    const cfg = node.config || {}
    switch (node.type) {
      case 'input_moderation': {
        const blocked = BLOCK_KEYWORDS.filter((k) => text.includes(k))
        if (blocked.length) {
          ctx.mode = 'blocked'
          ctx.reply = BLOCK_REPLY
          push(node, 'blocked', `命中违规关键词「${blocked.join('、')}」，mode=blocked，直接拦截回复`, { action: 'block', matched: blocked })
          break
        }
        const cleaned = text.replace(MISSING_YOU, '')
        const crisis = CRISIS_KEYWORDS.filter((k) => cleaned.includes(k))
        if (crisis.length) {
          ctx.mode = 'care'
          push(node, 'ok', `命中危机信号「${crisis.join('、')}」，mode=care，切换关怀模式`, { action: 'care_mode', matched: crisis })
        } else {
          push(node, 'ok', '审核通过，mode=normal', { action: 'pass' })
        }
        break
      }
      case 'intent': {
        if (ctx.mode === 'care') {
          ctx.intent = 'crisis'; ctx.emotion = 'distressed'
        } else {
          const hit = INTENT_RULES.find(([, kws]) => kws.some((k) => text.includes(k)))
          ctx.intent = hit ? hit[0] : 'daily_chat'
          ctx.emotion = ctx.intent === 'grief' ? 'grieving' : 'calm'
        }
        push(node, 'ok', `intent=${ctx.intent}，emotion=${ctx.emotion}（关键词分类 mock）`, { intent: ctx.intent, emotion: ctx.emotion, mocked: true })
        break
      }
      case 'memory_retrieve':
      case 'knowledge_retrieve': {
        const limit = cfg.limit ?? 5
        if (ctx.mode !== 'normal') {
          push(node, 'skipped', `mode=${ctx.mode}，跳过检索`, { reason: `mode=${ctx.mode}` })
        } else {
          push(node, 'ok', `按 limit=${limit} 检索并注入上下文（模拟：无真实数据，条数未知）`, { limit, mocked: true })
        }
        break
      }
      case 'condition': {
        ctx.branch = { care: 'care_mode', blocked: 'blocked' }[ctx.mode] || 'normal_generate'
        const branchCfg = (cfg.branches || []).find((b) => b.name === ctx.branch)
        push(node, 'ok', `mode=${ctx.mode} → 分支 ${ctx.branch}${branchCfg && branchCfg.target ? `（连向 ${branchCfg.target}）` : ''}`, { branch: ctx.branch, mode: ctx.mode })
        break
      }
      case 'llm_generate': {
        if (!cfg.prompt_ref) {
          push(node, 'error', '缺少 prompt_ref，运行时将校验失败', { error: 'missing prompt_ref' })
          break
        }
        if (ctx.mode === 'blocked') {
          push(node, 'skipped', '输入已拦截，跳过生成', { reason: 'input_blocked' })
        } else if (ctx.mode === 'care') {
          ctx.reply = CARE_REPLY
          push(node, 'ok', '关怀模式：停角色扮演，走关怀模板（不调用模型）', { mode: 'care', model: 'care_template', mocked: true })
        } else {
          ctx.reply = `（模拟回复）已按 ${cfg.prompt_ref} 生成回应，真实内容由模型在运行时产生。`
          push(node, 'ok', `以 ${cfg.prompt_ref} 为生成指令调用模型（模拟，未真实调用）`, { mode: 'normal', prompt_ref: cfg.prompt_ref, mocked: true })
        }
        break
      }
      case 'tool_call': {
        const tools = Array.isArray(cfg.tools) ? cfg.tools : []
        if (!tools.length || ctx.mode !== 'normal') {
          push(node, 'skipped', !tools.length ? '未启用任何工具，跳过' : `mode=${ctx.mode}，跳过工具调用`, { tools, reason: 'no_tools_enabled' })
        } else {
          push(node, 'ok', `调用工具 ${tools.join('、')}（后端 mock，仅回占位结果）`, { tools, mocked: true })
        }
        break
      }
      case 'output_moderation': {
        if (!ctx.reply) push(node, 'skipped', '回复为空，跳过输出审核', { reason: 'empty_reply' })
        else push(node, 'ok', '身份披露/危险内容检查通过（模拟回复无违规表述）', { action: 'pass' })
        break
      }
      case 'memory_write': {
        if (ctx.mode !== 'normal') push(node, 'skipped', `mode=${ctx.mode}，关怀/拦截轮次不写入长期记忆`, { reason: `mode=${ctx.mode}` })
        else push(node, 'ok', '本轮对话沉淀为记忆候选（模拟，未真实写入）', { mocked: true })
        break
      }
      default:
        push(node, 'error', `未知节点类型 ${node.type}`, {})
    }
  }

  if (!ctx.reply) ctx.reply = ctx.mode === 'care' ? CARE_REPLY : '我听着呢，你慢慢说。'
  return { traces, reply: ctx.reply, mode: ctx.mode, intent: ctx.intent, branch: ctx.branch }
}
