<template>
  <div class="tpl-editor">
    <div class="tpl-vars">
      <span class="tpl-vars-label">插入变量</span>
      <el-tag
        v-for="v in variables" :key="v.name" size="small" class="tpl-var-chip"
        :title="`${v.label}，示例：${v.sample}`" @click="insertVariable(v.name)"
      >{{ v.name }}</el-tag>
    </div>

    <div class="tpl-wrap">
      <!-- 高亮层与透明 textarea 叠放，滚动同步 -->
      <pre ref="highlightRef" class="tpl-highlight" aria-hidden="true"><code v-html="highlightedHtml" /></pre>
      <textarea
        ref="textareaRef" :value="modelValue" class="tpl-textarea" spellcheck="false"
        :placeholder="placeholder" @input="onInput" @scroll="syncScroll"
        @keydown="onKeydown" @click="updateAutocomplete" @keyup="updateAutocomplete"
      />
      <div v-if="ac.visible && ac.items.length" class="tpl-ac" :style="{ top: ac.top + 'px', left: ac.left + 'px' }">
        <div
          v-for="(item, i) in ac.items" :key="item.name"
          class="tpl-ac-item" :class="{ active: i === ac.index }"
          @mousedown.prevent="applyAutocomplete(item.name)"
        >
          <span class="tpl-ac-name">{{ item.name }}</span>
          <span class="tpl-ac-label">{{ item.label }}</span>
        </div>
      </div>
    </div>

    <div v-if="errors.length" class="tpl-errors">
      <div v-for="(e, i) in errors" :key="i" class="tpl-error">⚠ {{ e }}</div>
    </div>
    <div v-else-if="usedVariables.length" class="tpl-ok">
      已用变量：{{ usedVariables.join('、') }}（均为后端可用变量）
    </div>

    <div class="tpl-preview-head">
      <span>预览（示例值渲染）</span>
      <el-switch v-model="showPreview" size="small" />
    </div>
    <div v-if="showPreview" class="tpl-preview">{{ previewText || '（模板为空）' }}</div>
  </div>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  variables: { type: Array, required: true }, // [{name,label,sample}]
  placeholder: { type: String, default: '支持 Jinja 变量，如 {{ character_name }}、{{ call_me }}；输入 {{ 触发变量补全' }
})
const emit = defineEmits(['update:modelValue', 'update:errors'])

const textareaRef = ref(null)
const highlightRef = ref(null)
const showPreview = ref(true)
const ac = reactive({ visible: false, items: [], index: 0, top: 28, left: 12, start: -1 })

const knownNames = computed(() => new Set(props.variables.map((v) => v.name)))

const escapeHtml = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/** 提取 {{ ... }} 中的根变量名（忽略过滤器与属性访问）。 */
function extractVariables(text) {
  const names = []
  const re = /\{\{\s*([A-Za-z_][A-Za-z0-9_]*)/g
  let m
  while ((m = re.exec(text || ''))) names.push(m[1])
  return names
}

const usedVariables = computed(() => [...new Set(extractVariables(props.modelValue))])

const errors = computed(() => {
  const text = props.modelValue || ''
  const list = []
  const unknown = usedVariables.value.filter((n) => !knownNames.value.has(n))
  if (unknown.length) {
    list.push(`未知变量 ${unknown.map((n) => `{{ ${n} }}`).join('、')}：后端渲染为 StrictUndefined，运行时会报错。可用变量见上方标签。`)
  }
  const opens = (text.match(/\{\{/g) || []).length
  const closes = (text.match(/\}\}/g) || []).length
  if (opens !== closes) list.push(`变量括号不配对：{{ 出现 ${opens} 次，}} 出现 ${closes} 次`)
  if (/\{\{\s*\}\}/.test(text)) list.push('存在空变量 {{ }}')
  for (const [open, close] of [['if', 'endif'], ['for', 'endfor']]) {
    const o = (text.match(new RegExp(`\\{%-?\\s*${open}\\b`, 'g')) || []).length
    const c = (text.match(new RegExp(`\\{%-?\\s*${close}\\b`, 'g')) || []).length
    if (o !== c) list.push(`Jinja 标签不配对：{% ${open} %} ${o} 次，{% ${close} %} ${c} 次`)
  }
  return list
})
watch(errors, (v) => emit('update:errors', v), { immediate: true })

const highlightedHtml = computed(() => {
  const text = props.modelValue || ''
  let html = ''
  let last = 0
  const re = /\{\{[\s\S]*?\}\}|\{%[\s\S]*?%\}/g
  let m
  while ((m = re.exec(text))) {
    html += escapeHtml(text.slice(last, m.index))
    const token = m[0]
    let cls = 'tpl-tag'
    if (token.startsWith('{{')) {
      const name = (token.match(/\{\{\s*([A-Za-z_][A-Za-z0-9_]*)/) || [])[1]
      cls = name && knownNames.value.has(name) ? 'tpl-var' : 'tpl-var-bad'
    }
    html += `<span class="${cls}">${escapeHtml(token)}</span>`
    last = m.index + token.length
  }
  html += escapeHtml(text.slice(last))
  return html + '\n' // 末尾换行保证高亮层高度与 textarea 一致
})

const previewText = computed(() => {
  const sample = Object.fromEntries(props.variables.map((v) => [v.name, v.sample]))
  return (props.modelValue || '')
    .replace(/\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|[^}]*)?\}\}/g, (_, name) =>
      knownNames.value.has(name) ? sample[name] : `⚠{{ ${name} }}`)
    .replace(/\{%[\s\S]*?%\}/g, '')
})

function onInput(e) {
  emit('update:modelValue', e.target.value)
  nextTick(updateAutocomplete)
}
function syncScroll() {
  if (highlightRef.value && textareaRef.value) {
    highlightRef.value.scrollTop = textareaRef.value.scrollTop
    highlightRef.value.scrollLeft = textareaRef.value.scrollLeft
  }
}

function setValueWithCursor(next, cursor) {
  emit('update:modelValue', next)
  nextTick(() => {
    const ta = textareaRef.value
    if (ta) {
      ta.focus()
      ta.setSelectionRange(cursor, cursor)
      syncScroll()
    }
    ac.visible = false
  })
}

function insertVariable(name) {
  const ta = textareaRef.value
  const text = props.modelValue || ''
  const start = ta ? ta.selectionStart : text.length
  const end = ta ? ta.selectionEnd : text.length
  const snippet = `{{ ${name} }}`
  setValueWithCursor(text.slice(0, start) + snippet + text.slice(end), start + snippet.length)
}

/** 输入 {{ 后（未闭合）触发变量自动补全。 */
function updateAutocomplete() {
  const ta = textareaRef.value
  if (!ta) return
  const pos = ta.selectionStart
  const before = (props.modelValue || '').slice(0, pos)
  const m = before.match(/\{\{\s*([A-Za-z_][A-Za-z0-9_]*)?$/)
  if (!m) {
    ac.visible = false
    return
  }
  const partial = m[1] || ''
  ac.items = props.variables.filter((v) => v.name.startsWith(partial))
  ac.index = 0
  ac.start = pos - partial.length
  ac.visible = ac.items.length > 0
  // 粗略定位：按行数估算纵向位置
  const lines = before.split('\n').length
  ac.top = Math.min(28 + (lines - 1) * 20 - ta.scrollTop, 220)
  ac.left = 12
}

function applyAutocomplete(name) {
  const ta = textareaRef.value
  const text = props.modelValue || ''
  const pos = ta ? ta.selectionStart : text.length
  const after = text.slice(pos)
  const closing = after.startsWith(' }}') ? '' : ' }}'
  const inserted = `${name}${closing}`
  setValueWithCursor(text.slice(0, ac.start) + inserted + after, ac.start + inserted.length)
}

function onKeydown(e) {
  if (!ac.visible) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    ac.index = (ac.index + 1) % ac.items.length
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    ac.index = (ac.index - 1 + ac.items.length) % ac.items.length
  } else if (e.key === 'Enter' || e.key === 'Tab') {
    e.preventDefault()
    applyAutocomplete(ac.items[ac.index].name)
  } else if (e.key === 'Escape') {
    ac.visible = false
  }
}
</script>

<style scoped>
.tpl-vars { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 8px; }
.tpl-vars-label { font-size: 12px; color: #909399; margin-right: 2px; }
.tpl-var-chip { cursor: pointer; font-family: ui-monospace, Menlo, Consolas, monospace; }
.tpl-var-chip:hover { border-color: #409eff; color: #409eff; }
.tpl-wrap { position: relative; border: 1px solid #dcdfe6; border-radius: 6px; background: #fff; }
.tpl-wrap:focus-within { border-color: #409eff; }
.tpl-highlight, .tpl-textarea {
  margin: 0; padding: 10px 12px; height: 180px; box-sizing: border-box;
  font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px; line-height: 20px;
  white-space: pre-wrap; word-break: break-word; overflow: auto;
}
.tpl-highlight { position: absolute; inset: 0; pointer-events: none; color: #303133; }
.tpl-textarea {
  position: relative; width: 100%; border: none; outline: none; resize: vertical;
  background: transparent; color: transparent; caret-color: #303133;
}
.tpl-textarea::selection { background: rgba(64, 158, 255, 0.25); }
.tpl-highlight :deep(.tpl-var) { background: #dcfce7; color: #166534; border-radius: 3px; }
.tpl-highlight :deep(.tpl-var-bad) { background: #fee2e2; color: #b91c1c; border-radius: 3px; }
.tpl-highlight :deep(.tpl-tag) { background: #fef3c7; color: #92400e; border-radius: 3px; }
.tpl-ac {
  position: absolute; z-index: 10; min-width: 240px; max-height: 220px; overflow: auto;
  background: #fff; border: 1px solid #dcdfe6; border-radius: 6px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12); padding: 4px;
}
.tpl-ac-item { display: flex; justify-content: space-between; gap: 16px; padding: 6px 8px; border-radius: 4px; cursor: pointer; font-size: 13px; }
.tpl-ac-item.active { background: #ecf5ff; }
.tpl-ac-name { font-family: ui-monospace, Menlo, Consolas, monospace; }
.tpl-ac-label { color: #909399; }
.tpl-errors { margin-top: 8px; }
.tpl-error { color: #b91c1c; font-size: 13px; line-height: 1.6; }
.tpl-ok { margin-top: 8px; color: #15803d; font-size: 13px; }
.tpl-preview-head { display: flex; justify-content: space-between; align-items: center; margin: 12px 0 6px; font-size: 13px; color: #606266; }
.tpl-preview {
  background: #f5f7fa; border: 1px solid #ebeef5; border-radius: 6px;
  padding: 10px 12px; font-size: 13px; line-height: 1.7; white-space: pre-wrap; word-break: break-word;
}
</style>
