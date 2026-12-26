/**
 * LogicFlow 自定义节点：HtmlNode 卡片（色标 + 中文名 + id + 配置摘要 + 状态徽标）。
 * 真实节点类型与 config 放在 properties.nodeType / properties.config，
 * properties.status 仅用于校验/试运行高亮，不进 DSL、不进撤销历史。
 */
import { HtmlNode, HtmlNodeModel } from '@logicflow/core'
import { NODE_DEF_MAP, configSummary, nodeLabel } from './nodeTypes.js'
import { findCycleNodeIds } from './dsl.js'

export const FLOW_NODE_TYPE = 'flow-node'
export const NODE_WIDTH = 204
export const NODE_HEIGHT = 66

const STATUS_TEXT = {
  error: '校验错误', warning: '警告', running: '执行中',
  ok: '完成', skipped: '跳过', blocked: '已拦截'
}

const escapeHtml = (s) => String(s ?? '')
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;')

class FlowNodeModel extends HtmlNodeModel {
  setAttributes() {
    this.width = NODE_WIDTH
    this.height = NODE_HEIGHT
    this.text.editable = false
  }

  // 左入右出两个锚点，符合流程方向
  getDefaultAnchor() {
    const { x, y, width, id } = this
    return [
      { x: x - width / 2, y, id: `${id}_in`, type: 'left' },
      { x: x + width / 2, y, id: `${id}_out`, type: 'right' }
    ]
  }

  getAnchorStyle() {
    const style = super.getAnchorStyle()
    return { ...style, fill: '#fff', stroke: '#94a3b8', strokeWidth: 1.5, r: 5 }
  }

  // status 变化（校验/试运行高亮）不进撤销栈
  getHistoryData() {
    const data = this.getData()
    if (data.properties) delete data.properties.status
    return data
  }

  getConnectedSourceRules() {
    return [
      {
        message: '不能连到自身',
        validate: (source, target) => source.id !== target.id
      },
      {
        message: '这两个节点之间已有连线',
        validate: (source, target) =>
          !this.graphModel.edges.some(
            (e) => e.sourceNodeId === source.id && e.targetNodeId === target.id
          )
      },
      {
        message: '连线会形成环，流程应为 DAG',
        validate: (source, target) => {
          const nodes = this.graphModel.nodes.map((n) => ({ id: n.id }))
          const edges = this.graphModel.edges.map((e) => [e.sourceNodeId, e.targetNodeId])
          edges.push([source.id, target.id])
          return findCycleNodeIds(nodes, edges).length === 0
        }
      }
    ]
  }
}

class FlowNodeView extends HtmlNode {
  setHtml(rootEl) {
    const { properties, id } = this.props.model
    const def = NODE_DEF_MAP[properties.nodeType] || {}
    const status = properties.status || ''
    const label = properties.label || nodeLabel(properties.nodeType)
    const summary = configSummary(properties.nodeType, properties.config || {})
    rootEl.innerHTML = `
      <div class="flow-node-card ${status ? `is-${status}` : ''}" style="--node-color:${def.color || '#64748b'};--node-bg:${def.bg || '#f1f5f9'}">
        <div class="flow-node-icon">${escapeHtml(def.glyph || '?')}</div>
        <div class="flow-node-main">
          <div class="flow-node-title">
            <span class="flow-node-label">${escapeHtml(label)}</span>
            ${status ? `<span class="flow-node-status is-${status}">${STATUS_TEXT[status] || status}</span>` : ''}
          </div>
          <div class="flow-node-sub">${escapeHtml(id)} · ${escapeHtml(summary)}</div>
        </div>
      </div>`
  }
}

export function registerFlowNode(lf) {
  lf.register({ type: FLOW_NODE_TYPE, view: FlowNodeView, model: FlowNodeModel })
}
