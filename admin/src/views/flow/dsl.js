/**
 * DSL <-> LogicFlow 图数据互转 + 本地校验。
 *
 * 后端 DSL（admin.py _normalize_dsl / flow_engine）：
 *   { version, nodes: [{ id, type, config }], edges: [[from, to]] }
 * 保存时后端会丢弃 nodes 的其它字段、edges 只保留二元组，因此画布信息这样持久化：
 *   - 节点坐标/显示名 -> config._ui = { x, y, label }
 *   - 边标签 -> condition 节点 config.branches[].target/label；
 *               其它节点 config._ui.edge_labels = { [targetId]: label }
 *
 * 重要：后端 flow_engine.execute 按 nodes 数组顺序执行（不按边拓扑），
 * 故 graphToDsl 会把节点拓扑排序后再输出，保证执行顺序与画布连线一致。
 */
import { NODE_DEF_MAP, nodeLabel } from './nodeTypes.js'

export const clone = (v) => JSON.parse(JSON.stringify(v ?? null))

/** 与后端 default_workflow() 一致的内置示例（覆盖全部 9 类节点）。 */
export const DEFAULT_DSL = {
  version: 1,
  nodes: [
    { id: 'n_input', type: 'input_moderation', config: {} },
    { id: 'n_intent', type: 'intent', config: {} },
    { id: 'n_memory', type: 'memory_retrieve', config: { limit: 5 } },
    { id: 'n_knowledge', type: 'knowledge_retrieve', config: { limit: 5 } },
    { id: 'n_condition', type: 'condition', config: { care_on_crisis: true, block_on_violation: true } },
    { id: 'n_llm', type: 'llm_generate', config: { prompt_ref: 'prompt://memorial/reply' } },
    { id: 'n_tool', type: 'tool_call', config: { tools: [] } },
    { id: 'n_output', type: 'output_moderation', config: {} },
    { id: 'n_write', type: 'memory_write', config: {} }
  ],
  edges: [
    ['n_input', 'n_intent'], ['n_intent', 'n_memory'], ['n_memory', 'n_knowledge'],
    ['n_knowledge', 'n_condition'], ['n_condition', 'n_llm'], ['n_llm', 'n_tool'],
    ['n_tool', 'n_output'], ['n_output', 'n_write']
  ]
}

export function uniqueNodeId(type, existingIds) {
  const base = type.replace(/_moderation$/, '').replace(/_retrieve$/, '').replace(/_generate$/, '').replace(/_call$/, '').replace(/_write$/, '_write')
  const prefix = `n_${base}`
  if (!existingIds.has(prefix)) return prefix
  let i = 2
  while (existingIds.has(`${prefix}_${i}`)) i += 1
  return `${prefix}_${i}`
}

/** 拓扑排序（稳定：同层保持原顺序）；有环时环上节点按原顺序追加在末尾。 */
export function topoSort(nodes, edges) {
  const ids = nodes.map((n) => n.id)
  const idSet = new Set(ids)
  const indeg = new Map(ids.map((id) => [id, 0]))
  const adj = new Map(ids.map((id) => [id, []]))
  for (const [a, b] of edges) {
    if (!idSet.has(a) || !idSet.has(b) || a === b) continue
    adj.get(a).push(b)
    indeg.set(b, indeg.get(b) + 1)
  }
  const queue = ids.filter((id) => indeg.get(id) === 0)
  const order = []
  while (queue.length) {
    const id = queue.shift()
    order.push(id)
    for (const next of adj.get(id)) {
      indeg.set(next, indeg.get(next) - 1)
      if (indeg.get(next) === 0) queue.push(next)
    }
  }
  for (const id of ids) if (!order.includes(id)) order.push(id)
  const byId = new Map(nodes.map((n) => [n.id, n]))
  return order.map((id) => byId.get(id))
}

export function findCycleNodeIds(nodes, edges) {
  const adj = new Map(nodes.map((n) => [n.id, []]))
  for (const [a, b] of edges) if (adj.has(a) && adj.has(b)) adj.get(a).push(b)
  const state = new Map()
  const stack = []
  let cycle = []
  const dfs = (u) => {
    state.set(u, 1)
    stack.push(u)
    for (const w of adj.get(u) || []) {
      if (state.get(w) === 1) {
        cycle = stack.slice(stack.indexOf(w))
        return true
      }
      if (!state.get(w) && dfs(w)) return true
    }
    stack.pop()
    state.set(u, 2)
    return false
  }
  for (const n of nodes) if (!state.get(n.id) && dfs(n.id)) break
  return cycle
}

/** 无坐标时按拓扑深度自动布局：深度定 x，同深度按顺序排 y。 */
export function autoLayoutPositions(nodes, edges) {
  const sorted = topoSort(nodes, edges)
  const depth = new Map(nodes.map((n) => [n.id, 0]))
  for (const n of sorted) {
    for (const [a, b] of edges) {
      if (a === n.id && depth.has(b)) depth.set(b, Math.max(depth.get(b), depth.get(a) + 1))
    }
  }
  const perDepth = new Map()
  const pos = new Map()
  for (const n of sorted) {
    const d = depth.get(n.id) || 0
    const idx = perDepth.get(d) || 0
    perDepth.set(d, idx + 1)
    pos.set(n.id, { x: 140 + d * 230, y: 110 + idx * 120 })
  }
  // 同深度多节点时整体居中
  for (const [d, count] of perDepth) {
    if (count <= 1) continue
    for (const n of sorted) {
      if (depth.get(n.id) === d) pos.get(n.id).y -= ((count - 1) * 120) / 2 - 0
    }
  }
  return pos
}

function edgeLabelFor(fromNode, toId) {
  const cfg = (fromNode && fromNode.config) || {}
  if (fromNode && fromNode.type === 'condition') {
    const branch = (cfg.branches || []).find((b) => b.target === toId)
    if (branch) return branch.label || branch.name || ''
  }
  return (cfg._ui && cfg._ui.edge_labels && cfg._ui.edge_labels[toId]) || ''
}

/** DSL -> LogicFlow graphData。节点统一用自定义类型 flow-node，真实类型放 properties.nodeType。 */
export function dslToGraph(dsl) {
  const nodes = (dsl && dsl.nodes) || []
  const edges = ((dsl && dsl.edges) || []).filter((e) => Array.isArray(e) && e.length === 2)
  const layout = autoLayoutPositions(nodes, edges)
  const byId = new Map(nodes.map((n) => [n.id, n]))
  return {
    nodes: nodes.map((n) => {
      const config = clone(n.config || {})
      const ui = config._ui || {}
      const fallback = layout.get(n.id) || { x: 140, y: 110 }
      return {
        id: n.id,
        type: 'flow-node',
        x: typeof ui.x === 'number' ? ui.x : fallback.x,
        y: typeof ui.y === 'number' ? ui.y : fallback.y,
        properties: {
          nodeType: n.type,
          label: ui.label || nodeLabel(n.type),
          config,
          status: ''
        }
      }
    }),
    edges: edges
      .filter(([a, b]) => byId.has(a) && byId.has(b))
      .map(([a, b]) => ({
        id: `e_${a}__${b}`,
        type: 'polyline',
        sourceNodeId: a,
        targetNodeId: b,
        text: edgeLabelFor(byId.get(a), b) || undefined
      }))
  }
}

/** LogicFlow graphData -> DSL（节点拓扑排序，坐标/边标签写回 config）。 */
export function graphToDsl(graph, version = 1) {
  const gNodes = (graph && graph.nodes) || []
  const gEdges = (graph && graph.edges) || []
  const edges = gEdges.map((e) => [e.sourceNodeId, e.targetNodeId])
  const edgeText = new Map(gEdges.map((e) => [`${e.sourceNodeId}->${e.targetNodeId}`, (e.text && (e.text.value ?? e.text)) || '']))

  const nodes = gNodes.map((n) => {
    const props = n.properties || {}
    const config = clone(props.config || {})
    const ui = { ...(config._ui || {}), x: Math.round(n.x), y: Math.round(n.y) }
    if (props.label && props.label !== nodeLabel(props.nodeType)) ui.label = props.label
    else delete ui.label
    // 边标签回写
    const outLabels = {}
    for (const [a, b] of edges) {
      if (a !== n.id) continue
      const text = String(edgeText.get(`${a}->${b}`) || '').trim()
      if (text) outLabels[b] = text
    }
    if (props.nodeType === 'condition' && Array.isArray(config.branches)) {
      // 分支 target 以实际连线为准：标签命中分支名/标签则绑定该分支
      const targets = edges.filter(([a]) => a === n.id).map(([, b]) => b)
      config.branches = config.branches.map((branch) => {
        const hit = targets.find((t) => outLabels[t] && (outLabels[t] === branch.label || outLabels[t] === branch.name))
        return { ...branch, target: hit || (targets.includes(branch.target) ? branch.target : '') }
      })
      delete ui.edge_labels
    } else if (Object.keys(outLabels).length) {
      ui.edge_labels = outLabels
    } else {
      delete ui.edge_labels
    }
    config._ui = ui
    return { id: n.id, type: props.nodeType, config }
  })

  return { version, nodes: topoSort(nodes, edges), edges }
}

/**
 * 本地校验：镜像后端 flow_engine.validate + admin._validate_dsl，并补充画布层检查。
 * 返回 [{ message, nodeId?, edge? }]，便于高亮定位；warnings 同构。
 */
export function localValidate(dsl) {
  const errors = []
  const warnings = []
  const nodes = (dsl && dsl.nodes) || []
  const edges = (dsl && dsl.edges) || []
  const ids = nodes.map((n) => n.id)
  const idSet = new Set(ids)

  if (!nodes.length) errors.push({ message: '画布没有节点' })
  const seen = new Set()
  for (const n of nodes) {
    if (!n.id) errors.push({ message: '存在缺少 id 的节点' })
    if (seen.has(n.id)) errors.push({ message: `节点 id 重复：${n.id}`, nodeId: n.id })
    seen.add(n.id)
    if (!NODE_DEF_MAP[n.type]) {
      errors.push({ message: `未知节点类型 ${n.type}（节点 ${n.id}）`, nodeId: n.id })
      continue
    }
    const cfg = n.config || {}
    if (n.type === 'llm_generate') {
      if (!cfg.prompt_ref) {
        errors.push({ message: `节点 ${n.id} 缺少 prompt_ref 引用`, nodeId: n.id })
      } else if (!/^prompt:\/\/[^\s]+$/.test(cfg.prompt_ref)) {
        errors.push({ message: `节点 ${n.id} 的 prompt_ref 格式应为 prompt://<key>，当前为 ${cfg.prompt_ref}`, nodeId: n.id })
      }
    }
    if (n.type === 'tool_call' && cfg.tools !== undefined && !Array.isArray(cfg.tools)) {
      errors.push({ message: `节点 ${n.id} 的 tools 配置必须是列表`, nodeId: n.id })
    }
    if ((n.type === 'memory_retrieve' || n.type === 'knowledge_retrieve') && cfg.limit !== undefined) {
      if (!Number.isInteger(cfg.limit) || cfg.limit < 1 || cfg.limit > 50) {
        errors.push({ message: `节点 ${n.id} 的 limit 应为 1–50 的整数`, nodeId: n.id })
      }
    }
    if (n.type === 'condition' && Array.isArray(cfg.branches)) {
      for (const b of cfg.branches) {
        if (b.target && !idSet.has(b.target)) {
          errors.push({ message: `节点 ${n.id} 的分支「${b.label || b.name}」指向不存在的节点 ${b.target}`, nodeId: n.id })
        }
      }
    }
  }

  const edgeSeen = new Set()
  for (const [a, b] of edges) {
    if (!idSet.has(a) || !idSet.has(b)) {
      errors.push({ message: `边 ${a}->${b} 引用了不存在的节点`, nodeId: idSet.has(a) ? a : b, edge: [a, b] })
    }
    if (a === b) errors.push({ message: `节点 ${a} 不能连到自身`, nodeId: a, edge: [a, b] })
    const key = `${a}->${b}`
    if (edgeSeen.has(key)) errors.push({ message: `边 ${key} 重复`, nodeId: a, edge: [a, b] })
    edgeSeen.add(key)
  }

  const cycle = findCycleNodeIds(nodes, edges)
  if (cycle.length) {
    errors.push({ message: `画布存在环（流程应为 DAG）：${[...cycle, cycle[0]].join(' → ')}`, nodeId: cycle[0] })
  }

  const types = new Set(nodes.map((n) => n.type))
  if (nodes.length && !types.has('input_moderation')) {
    warnings.push({ message: '缺少 input_moderation 节点：用户输入将不经审核' })
  }
  if (nodes.length && !types.has('output_moderation')) {
    warnings.push({ message: '缺少 output_moderation 节点：模型输出将不经审核' })
  }
  if (nodes.length > 1) {
    const linked = new Set(edges.flat())
    for (const n of nodes) {
      if (!linked.has(n.id)) {
        warnings.push({ message: `节点 ${n.id}（${nodeLabel(n.type)}）未与任何节点连线，执行顺序仅按拓扑位置决定`, nodeId: n.id })
      }
    }
  }
  return { valid: errors.length === 0, errors, warnings }
}

/** 把后端校验返回的字符串错误映射到节点 id（用于高亮定位）。 */
export function mapBackendErrors(messages, nodeIds) {
  return (messages || []).map((message) => {
    const text = String(message)
    const edgeMatch = text.match(/边\s*([^\s-]+)->([^\s]+)/)
    const hit = [...nodeIds]
      .sort((a, b) => b.length - a.length)
      .find((id) => id && text.includes(id))
    return {
      message: text,
      nodeId: hit || (edgeMatch ? edgeMatch[1] : undefined),
      edge: edgeMatch ? [edgeMatch[1], edgeMatch[2]] : undefined
    }
  })
}

/** 导入 JSON 归一化：接受后端 DSL，或 { dsl: {...} } 包装，或 LogicFlow graphData。 */
export function normalizeImported(raw) {
  if (!raw || typeof raw !== 'object') throw new Error('JSON 顶层必须是对象')
  const dsl = raw.dsl && typeof raw.dsl === 'object' ? raw.dsl : raw
  if (!Array.isArray(dsl.nodes)) throw new Error('缺少 nodes 数组，不是流程 DSL')
  const looksLikeGraph = dsl.nodes.some((n) => n && n.properties && n.properties.nodeType)
  if (looksLikeGraph) {
    return graphToDsl({ nodes: dsl.nodes, edges: dsl.edges || [] }, dsl.version || 1)
  }
  const nodes = dsl.nodes.map((n) => {
    if (!n || typeof n !== 'object') throw new Error('nodes 中存在非对象元素')
    const config = clone(n.config || {})
    if (typeof n.x === 'number' || typeof n.y === 'number') {
      config._ui = { ...(config._ui || {}), x: n.x, y: n.y }
    }
    return { id: String(n.id || ''), type: n.type || '', config }
  })
  const edges = (dsl.edges || []).map((e) => {
    if (Array.isArray(e) && e.length === 2) return [String(e[0]), String(e[1])]
    if (e && typeof e === 'object') {
      const a = e.from || e.source || e.sourceNodeId
      const b = e.to || e.target || e.targetNodeId
      if (a && b) return [String(a), String(b)]
    }
    throw new Error('edges 元素应为 [from, to] 或 {sourceNodeId, targetNodeId}')
  })
  return { version: dsl.version || 1, nodes, edges }
}
