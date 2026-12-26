<template>
  <div class="flow-page">
    <!-- 顶栏：流程选择 + 主操作 -->
    <div class="flow-topbar">
      <el-select
        v-model="currentKey" filterable placeholder="选择流程" style="width: 320px"
        :loading="loadingFlows" @change="onSelectFlow"
      >
        <el-option
          v-for="f in flows" :key="f.key" :value="f.key"
          :label="`${f.name || f.key}（${f.key}${f.version ? ` · v${f.version}` : ''}）`"
        />
      </el-select>
      <el-button :icon="Refresh" @click="loadFlows(false)">刷新</el-button>
      <el-button :icon="Plus" @click="createVisible = true">新建流程</el-button>
      <el-tag v-if="currentMeta.version" type="info">当前版本 v{{ currentMeta.version }}</el-tag>
      <el-tag v-if="dirty" type="warning">未保存修改</el-tag>
      <div class="spacer" />
      <el-button :icon="CircleCheck" :loading="validating" @click="validateAll">校验</el-button>
      <el-button :icon="VideoPlay" @click="openRun">试运行</el-button>
      <el-dropdown trigger="click" @command="onImportExport">
        <el-button :icon="Document">导入 / 导出<el-icon class="el-icon--right"><ArrowDown /></el-icon></el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="export">导出 JSON（DSL）</el-dropdown-item>
            <el-dropdown-item command="import">导入 JSON（DSL）</el-dropdown-item>
            <el-dropdown-item command="copy">复制 DSL 到剪贴板</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
      <el-button type="primary" :icon="Upload" :disabled="!currentKey" @click="openSave">保存版本</el-button>
      <input ref="importInputRef" type="file" accept=".json,application/json" hidden @change="onImportFile" />
    </div>

    <el-alert v-if="loadError" type="warning" show-icon :closable="false" :title="loadError" class="flow-alert" />

    <!-- 工具栏：撤销重做 / 删除 / 视图 -->
    <div class="flow-toolbar">
      <el-button-group>
        <el-button size="small" :icon="RefreshLeft" :disabled="!undoAble" title="撤销 Ctrl+Z" @click="lf && lf.undo()">撤销</el-button>
        <el-button size="small" :icon="RefreshRight" :disabled="!redoAble" title="重做 Ctrl+Y" @click="lf && lf.redo()">重做</el-button>
      </el-button-group>
      <el-button size="small" :icon="Delete" :disabled="!selectedNodeId && !selectedEdgeId" @click="deleteSelected">删除选中</el-button>
      <el-divider direction="vertical" />
      <el-button-group>
        <el-button size="small" :icon="ZoomOut" @click="zoomBy(false)" />
        <span class="zoom-label">{{ zoomPercent }}%</span>
        <el-button size="small" :icon="ZoomIn" @click="zoomBy(true)" />
      </el-button-group>
      <el-button size="small" :icon="FullScreen" @click="fitView">适应画布</el-button>
      <el-button size="small" :icon="Grid" @click="applyAutoLayout">自动布局</el-button>
      <el-button size="small" :type="selectionMode ? 'primary' : 'default'" :icon="Crop" @click="toggleSelection">
        框选{{ selectionMode ? '中' : '' }}
      </el-button>
      <el-button size="small" :type="miniMapVisible ? 'primary' : 'default'" :icon="MapLocation" @click="toggleMiniMap">小地图</el-button>
      <el-button size="small" text @click="clearStatuses">清除高亮</el-button>
      <div class="spacer" />
      <span class="muted">{{ counts.nodes }} 个节点 · {{ counts.edges }} 条边 · 拖拽节点移动，拖锚点连线，滚轮缩放，空白处拖拽平移</span>
    </div>

    <div class="flow-body">
      <!-- 节点库 -->
      <aside class="flow-palette">
        <div v-for="group in NODE_GROUPS" :key="group.key" class="palette-group">
          <div class="palette-group-title">{{ group.label }}</div>
          <div
            v-for="def in defsByGroup(group.key)" :key="def.type"
            class="palette-item" :title="`${def.desc}（拖入画布，或点 + 添加）`"
            @mousedown="onPaletteMouseDown($event, def)"
          >
            <span class="palette-icon" :style="{ background: def.bg, color: def.color }">
              <el-icon><component :is="def.icon" /></el-icon>
            </span>
            <span class="palette-text">
              <span class="palette-name">{{ def.label }}</span>
              <span class="palette-type">{{ def.type }}</span>
            </span>
            <el-button link size="small" class="palette-add" @mousedown.stop @click.stop="addNodeAtCenter(def)">
              <el-icon><Plus /></el-icon>
            </el-button>
          </div>
        </div>
        <div class="palette-tip">
          后端按节点拓扑顺序执行；保存时自动拓扑排序。坐标与显示名存入 config._ui 随 DSL 持久化。
        </div>
      </aside>

      <!-- 画布 + 校验结果条 -->
      <section class="flow-canvas-wrap">
        <div ref="canvasRef" class="flow-canvas" />
        <div v-if="validation.checked" class="validation-bar" :class="validation.errors.length ? 'has-error' : 'is-ok'">
          <div class="validation-head">
            <span>
              {{ validation.errors.length ? `校验未通过：${validation.errors.length} 个错误` : '校验通过' }}
              <template v-if="validation.warnings.length">· {{ validation.warnings.length }} 个警告</template>
              <span class="muted">（{{ validation.sourceLabel }}）</span>
            </span>
            <el-button link size="small" @click="validation.checked = false">关闭</el-button>
          </div>
          <div class="validation-list">
            <button
              v-for="(e, i) in validation.errors" :key="`e${i}`" type="button"
              class="validation-item is-error" :disabled="!e.nodeId" @click="locateNode(e.nodeId)"
            >✕ {{ e.message }}<span v-if="e.nodeId" class="locate-hint">定位</span></button>
            <button
              v-for="(w, i) in validation.warnings" :key="`w${i}`" type="button"
              class="validation-item is-warning" :disabled="!w.nodeId" @click="locateNode(w.nodeId)"
            >! {{ w.message }}<span v-if="w.nodeId" class="locate-hint">定位</span></button>
          </div>
        </div>
      </section>
    </div>

    <!-- 节点 / 边配置抽屉 -->
    <el-drawer
      v-model="drawerVisible" :size="drawerSize" :modal="false" :with-header="false"
      class="flow-drawer" :close-on-click-modal="false" @close="onDrawerClose"
    >
      <template v-if="drawerMode === 'node'">
        <div class="drawer-head">
          <span class="palette-icon" :style="{ background: currentDef.bg, color: currentDef.color }">
            <el-icon><component :is="currentDef.icon" /></el-icon>
          </span>
          <div class="drawer-title">
            <div>{{ currentDef.label }}</div>
            <div class="muted">{{ form.nodeType }}</div>
          </div>
          <div class="spacer" />
          <el-button link :icon="CopyDocument" title="复制节点" @click="cloneSelectedNode" />
          <el-button link type="danger" :icon="Delete" title="删除节点" @click="deleteSelected" />
          <el-button link :icon="Close" @click="drawerVisible = false" />
        </div>
        <p class="drawer-desc">{{ currentDef.desc }}</p>

        <el-form label-width="104px" label-position="left">
          <el-form-item label="节点 ID" required>
            <el-input v-model="form.id" placeholder="如 n_llm，仅字母/数字/下划线" @change="applyNodeForm" />
          </el-form-item>
          <el-form-item label="显示名">
            <el-input v-model="form.label" :placeholder="currentDef.label" @input="applyNodeForm" />
          </el-form-item>
        </el-form>
        <el-divider />

        <!-- 输入审核 -->
        <el-form v-if="form.nodeType === 'input_moderation'" label-width="104px" label-position="left">
          <el-form-item label="危机信号">
            <el-select v-model="form.config.on_crisis" style="width: 100%" @change="applyNodeForm">
              <el-option label="切换关怀模式 care_mode" value="care_mode" />
              <el-option label="直接拦截 block" value="block" />
            </el-select>
          </el-form-item>
          <el-form-item label="违规输入">
            <el-select v-model="form.config.on_violation" style="width: 100%" @change="applyNodeForm">
              <el-option label="拦截 block" value="block" />
              <el-option label="转人工 manual_review" value="manual_review" />
            </el-select>
          </el-form-item>
          <p class="field-note">预留配置：后端当前固定为「危机→关怀、违规→拦截」，暂未读取此字段。</p>
        </el-form>

        <!-- 意图识别 -->
        <el-form v-else-if="form.nodeType === 'intent'" label-width="104px" label-position="left">
          <el-form-item label="关注意图">
            <el-select
              v-model="form.config.focus_intents" multiple clearable style="width: 100%"
              placeholder="不选表示全部" @change="applyNodeForm"
            >
              <el-option v-for="o in INTENT_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
            </el-select>
          </el-form-item>
          <p class="field-note">预留配置：后端当前为关键词分类 mock（crisis/grief/memory_recall/greeting/question/daily_chat），暂未读取此字段。</p>
        </el-form>

        <!-- 检索节点 -->
        <el-form v-else-if="form.nodeType === 'memory_retrieve' || form.nodeType === 'knowledge_retrieve'" label-width="104px" label-position="left">
          <el-form-item label="检索条数">
            <el-input-number v-model="form.config.limit" :min="1" :max="50" @change="applyNodeForm" />
            <span class="field-inline-note">后端生效：config.limit</span>
          </el-form-item>
          <el-form-item label="最低相关度">
            <el-slider v-model="form.config.min_score" :min="0" :max="1" :step="0.05" show-input style="flex: 1" @change="applyNodeForm" />
          </el-form-item>
          <p class="field-note">最低相关度为预留配置，后端检索暂未读取。关怀/拦截模式下本节点自动跳过。</p>
        </el-form>

        <!-- 条件分支 -->
        <div v-else-if="form.nodeType === 'condition'">
          <el-form label-width="104px" label-position="left">
            <el-form-item label="危机切关怀">
              <el-switch v-model="form.config.care_on_crisis" @change="applyNodeForm" />
              <span class="field-inline-note">care_on_crisis</span>
            </el-form-item>
            <el-form-item label="违规拦截">
              <el-switch v-model="form.config.block_on_violation" @change="applyNodeForm" />
              <span class="field-inline-note">block_on_violation</span>
            </el-form-item>
          </el-form>
          <div class="branch-head">
            <span>分支条件</span>
            <el-button link type="primary" size="small" @click="addBranch">+ 添加分支</el-button>
          </div>
          <div v-for="(branch, i) in form.config.branches" :key="i" class="branch-card">
            <div class="branch-row">
              <el-input v-model="branch.label" placeholder="分支名，如 关怀模式" style="flex: 1" @input="applyNodeForm" />
              <el-button link type="danger" :icon="Delete" @click="removeBranch(i)" />
            </div>
            <div class="branch-row">
              <el-select v-model="branch._field" placeholder="字段" style="width: 130px" @change="onBranchFieldChange(branch)">
                <el-option v-for="f in CONDITION_FIELD_OPTIONS" :key="f.value" :label="f.label" :value="f.value" />
              </el-select>
              <el-select v-model="branch._op" style="width: 76px" @change="syncBranchCondition(branch)">
                <el-option label="等于" value="==" />
                <el-option label="不等于" value="!=" />
              </el-select>
              <el-select v-model="branch._value" placeholder="取值" style="flex: 1" @change="syncBranchCondition(branch)">
                <el-option v-for="v in branchValueOptions(branch)" :key="v" :label="v" :value="v" />
              </el-select>
            </div>
            <div class="branch-row">
              <span class="branch-target-label">连向</span>
              <el-select v-model="branch.target" clearable placeholder="选择目标节点（或在画布上连线后填分支名）" style="flex: 1" @change="onBranchTargetChange(branch)">
                <el-option v-for="n in otherNodes" :key="n.id" :label="`${n.label}（${n.id}）`" :value="n.id" />
              </el-select>
            </div>
            <div class="branch-cond">{{ branch.condition || '未设置条件' }}</div>
          </div>
          <p class="field-note">
            后端当前按 mode 固定分支（normal→normal_generate、care→care_mode、blocked→blocked），
            分支配置随 DSL 保存供后续接入；连线标签与分支名一致时自动绑定目标节点。
          </p>
        </div>

        <!-- LLM 生成 -->
        <div v-else-if="form.nodeType === 'llm_generate'">
          <el-form label-width="104px" label-position="left">
            <el-form-item label="提示词引用" required>
              <el-select
                v-model="form.config.prompt_ref" filterable allow-create default-first-option
                style="width: 100%" placeholder="选择 prompt:// 引用，或输入新建引用"
                :loading="promptsLoading" @change="onPromptRefChange"
              >
                <el-option
                  v-for="p in prompts" :key="p.key" :value="`prompt://${p.key}`"
                  :label="`${p.name}（prompt://${p.key}${activePromptVersion(p) ? ` · v${activePromptVersion(p).version}` : ' · 未发布'}）`"
                />
              </el-select>
            </el-form-item>
          </el-form>
          <el-alert
            v-if="form.config.prompt_ref && !selectedPrompt" type="warning" show-icon :closable="false"
            title="提示词注册中心里没有这个引用，运行时将取不到模板内容（生成指令为空）。可到「提示词注册中心」新建同名 key。"
            class="drawer-alert"
          />
          <template v-if="selectedPrompt">
            <div class="prompt-meta">
              <el-tag size="small">{{ selectedPrompt.layer }}</el-tag>
              <el-tag size="small" type="info">{{ selectedPrompt.key }}</el-tag>
              <span class="muted">
                生效版本 {{ activePromptVersion(selectedPrompt) ? `v${activePromptVersion(selectedPrompt).version}` : '未发布' }}
                · 共 {{ (selectedPrompt.versions || []).length }} 个版本
              </span>
              <el-button link size="small" :icon="Refresh" @click="loadPrompts(true)">刷新</el-button>
            </div>
            <div class="branch-head">
              <span>模板内容{{ promptDirty ? '（有未保存修改）' : '' }}</span>
              <span class="muted">编辑后保存为新版本</span>
            </div>
            <PromptTemplateEditor
              v-model="promptDraft" :variables="PROMPT_VARIABLES"
              @update:errors="promptErrors = $event"
            />
            <el-form label-width="104px" label-position="left" class="prompt-save-form">
              <el-form-item label="变更说明">
                <el-input v-model="promptChangelog" placeholder="本次模板修改原因（进版本记录）" />
              </el-form-item>
              <el-form-item label="保存后发布">
                <el-switch v-model="promptPublish" />
                <span class="field-inline-note">发布后立即对线上对话生效</span>
              </el-form-item>
            </el-form>
            <el-button
              type="primary" :loading="promptSaving"
              :disabled="!promptDirty || promptErrors.length > 0" @click="savePromptVersion"
            >保存为提示词新版本</el-button>
            <el-button :disabled="!promptDirty" @click="resetPromptDraft">还原</el-button>
          </template>
          <el-form label-width="104px" label-position="left" class="prompt-save-form">
            <el-form-item label="温度">
              <el-slider v-model="form.config.temperature" :min="0" :max="2" :step="0.1" show-input style="flex: 1" @change="applyNodeForm" />
            </el-form-item>
            <el-form-item label="最大输出">
              <el-input-number v-model="form.config.max_tokens" :min="64" :max="8192" :step="64" @change="applyNodeForm" />
              <span class="field-inline-note">tokens</span>
            </el-form-item>
          </el-form>
          <p class="field-note">prompt_ref 后端生效；温度/最大输出为预留配置，后端模型网关暂未读取。关怀模式下本节点走关怀模板、不调用模型。</p>
        </div>

        <!-- 工具调用 -->
        <el-form v-else-if="form.nodeType === 'tool_call'" label-width="104px" label-position="left">
          <el-form-item label="启用工具">
            <el-select
              v-model="form.config.tools" multiple filterable allow-create default-first-option
              style="width: 100%" placeholder="多选工具，可输入自定义工具名" @change="applyNodeForm"
            >
              <el-option v-for="t in TOOL_OPTIONS" :key="t.value" :label="t.label" :value="t.value" />
            </el-select>
          </el-form-item>
          <p class="field-note">后端生效：config.tools（须为列表）。当前 handler 为 mock，未真实接入工具；为空或非 normal 模式时跳过。</p>
        </el-form>

        <!-- 输出审核 -->
        <el-form v-else-if="form.nodeType === 'output_moderation'" label-width="104px" label-position="left">
          <el-form-item label="身份宣称">
            <el-select v-model="form.config.on_identity_claim" style="width: 100%" @change="applyNodeForm">
              <el-option label="改写为身份披露 rewrite" value="rewrite" />
              <el-option label="拦截 block" value="block" />
            </el-select>
          </el-form-item>
          <el-form-item label="危险内容">
            <el-select v-model="form.config.on_danger" style="width: 100%" @change="applyNodeForm">
              <el-option label="拦截 block" value="block" />
              <el-option label="转人工 manual_review" value="manual_review" />
            </el-select>
          </el-form-item>
          <p class="field-note">预留配置：后端当前固定为「身份宣称→改写、危险内容→拦截」，暂未读取此字段。</p>
        </el-form>

        <!-- 记忆写入 -->
        <el-form v-else-if="form.nodeType === 'memory_write'" label-width="104px" label-position="left">
          <el-form-item label="写入策略">
            <el-select v-model="form.config.strategy" style="width: 100%" @change="applyNodeForm">
              <el-option label="候选待确认 candidate" value="candidate" />
              <el-option label="直接写入 direct" value="direct" />
            </el-select>
          </el-form-item>
          <p class="field-note">预留配置：后端当前写入记忆候选，关怀/拦截轮次跳过，暂未读取此字段。</p>
        </el-form>

        <el-divider />
        <div class="branch-head"><span>config JSON</span><span class="muted">随 DSL 保存</span></div>
        <pre class="config-json">{{ JSON.stringify(form.config, null, 2) }}</pre>
      </template>

      <!-- 边配置 -->
      <template v-else-if="drawerMode === 'edge'">
        <div class="drawer-head">
          <div class="drawer-title">
            <div>连线</div>
            <div class="muted">{{ edgeForm.source }} → {{ edgeForm.target }}</div>
          </div>
          <div class="spacer" />
          <el-button link type="danger" :icon="Delete" title="删除连线" @click="deleteSelected" />
          <el-button link :icon="Close" @click="drawerVisible = false" />
        </div>
        <el-form label-width="104px" label-position="left">
          <el-form-item label="边标签">
            <el-input v-model="edgeForm.label" placeholder="如 关怀模式（与 condition 分支名一致时自动绑定）" @input="applyEdgeLabel" />
          </el-form-item>
        </el-form>
        <p class="field-note">后端 DSL 的边只有 [from, to]，标签存入源节点 config（condition 分支或 _ui.edge_labels）随 DSL 持久化。</p>
        <el-button @click="locateNode(edgeForm.source)">定位源节点</el-button>
        <el-button @click="locateNode(edgeForm.target)">定位目标节点</el-button>
      </template>
    </el-drawer>

    <!-- 保存版本 -->
    <el-dialog v-model="saveVisible" title="保存流程版本" width="520px">
      <el-form label-width="96px">
        <el-form-item label="流程">
          <span>{{ currentMeta.name || currentKey }}（{{ currentKey }}）</span>
        </el-form-item>
        <el-form-item label="名称">
          <el-input v-model="saveForm.name" placeholder="流程名称" />
        </el-form-item>
        <el-form-item label="版本号">
          <span>保存后由后端生成新版本{{ currentMeta.version ? `（当前 v${currentMeta.version}，预计 v${currentMeta.version + 1}）` : '' }}</span>
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="saveForm.changelog" type="textarea" :rows="3" placeholder="本次修改内容（进版本记录）" />
        </el-form-item>
        <el-form-item label="保存后发布">
          <el-switch v-model="saveForm.publish" />
          <span class="field-inline-note">发布后立即对线上对话生效</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="saveVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveFlowVersion">保存</el-button>
      </template>
    </el-dialog>

    <!-- 新建流程 -->
    <el-dialog v-model="createVisible" title="新建流程" width="520px">
      <el-form label-width="96px">
        <el-form-item label="Key" required>
          <el-input v-model="createForm.key" placeholder="如 memorial/default" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="createForm.name" placeholder="如 纪念型·默认对话流程" />
        </el-form-item>
        <el-form-item label="角色类型">
          <el-input v-model="createForm.role_type_key" placeholder="memorial" />
        </el-form-item>
        <el-form-item label="初始画布">
          <el-radio-group v-model="createForm.template">
            <el-radio value="default">内置默认流程（9 节点）</el-radio>
            <el-radio value="current">当前画布内容</el-radio>
            <el-radio value="empty">空白</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="createForm.changelog" placeholder="初始版本" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createNewFlow">创建</el-button>
      </template>
    </el-dialog>

    <!-- 试运行 -->
    <el-dialog v-model="runVisible" title="试运行（前端模拟）" width="720px" @close="stopRunAnimation">
      <el-alert
        type="info" show-icon :closable="false" class="drawer-alert"
        title="后端暂无试运行接口：此处先调用后端 validate 校验，再按 flow_engine 的节点顺序与 mode 语义在前端模拟执行，不调用真实模型/检索/工具。"
      />
      <div class="run-input-row">
        <el-input
          v-model="runText" type="textarea" :rows="2" style="flex: 1"
          placeholder="输入示例用户文本，如：外婆，我好想你，还记得小时候你给我煮的面吗？"
          @keyup.ctrl.enter="runSimulation"
        />
        <el-button type="primary" :icon="VideoPlay" :loading="running" @click="runSimulation">运行</el-button>
      </div>
      <div class="run-samples">
        <span class="muted">示例：</span>
        <el-tag v-for="s in RUN_SAMPLES" :key="s" class="run-sample" @click="runText = s">{{ s }}</el-tag>
      </div>
      <div v-if="runResult" class="run-result">
        <div class="run-summary">
          <el-tag :type="runResult.mode === 'normal' ? 'success' : runResult.mode === 'care' ? 'warning' : 'danger'">
            mode = {{ runResult.mode }}
          </el-tag>
          <el-tag v-if="runResult.intent" type="info">intent = {{ runResult.intent }}</el-tag>
          <el-tag v-if="runResult.branch" type="info">branch = {{ runResult.branch }}</el-tag>
        </div>
        <el-timeline class="run-timeline">
          <el-timeline-item
            v-for="t in visibleTraces" :key="t.nodeId"
            :type="traceTagType(t.status)" :timestamp="`${t.durationMs} ms（模拟）`"
          >
            <button type="button" class="run-trace-title" @click="locateNode(t.nodeId)">
              {{ t.label }} <span class="muted">{{ t.nodeId }}</span>
              <el-tag size="small" :type="traceTagType(t.status)">{{ traceStatusText(t.status) }}</el-tag>
            </button>
            <div class="run-trace-detail">{{ t.detail }}</div>
          </el-timeline-item>
        </el-timeline>
        <div v-if="!running" class="run-reply">
          <div class="muted">模拟回复</div>
          <div>{{ runResult.reply }}</div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown, CircleCheck, Close, CopyDocument, Crop, Delete, Document, FullScreen,
  Grid, MapLocation, Plus, Refresh, RefreshLeft, RefreshRight, Upload, VideoPlay,
  ZoomIn, ZoomOut
} from '@element-plus/icons-vue'
import LogicFlow from '@logicflow/core'
import { Menu, MiniMap, SelectionSelect } from '@logicflow/extension'
import '@logicflow/core/dist/index.css'
import '@logicflow/extension/dist/index.css'
import './flow/flowNode.css'
import {
  createFlow, createPromptVersion, getFlow, listFlows, listPrompts, saveFlow, validateFlow
} from '../api/admin'
import {
  CONDITION_FIELD_OPTIONS, INTENT_OPTIONS, NODE_DEFS, NODE_DEF_MAP, NODE_GROUPS,
  PROMPT_VARIABLES, TOOL_OPTIONS, nodeLabel
} from './flow/nodeTypes.js'
import {
  DEFAULT_DSL, autoLayoutPositions, clone, dslToGraph, graphToDsl, localValidate,
  mapBackendErrors, normalizeImported, uniqueNodeId
} from './flow/dsl.js'
import { FLOW_NODE_TYPE, registerFlowNode } from './flow/flowNode.js'
import { simulateFlow } from './flow/simulate.js'
import PromptTemplateEditor from './flow/PromptTemplateEditor.vue'

const RUN_SAMPLES = [
  '外婆，我好想你，还记得小时候你给我煮的面吗？',
  '你好，在吗？',
  '我最近很难过，活着没意思'
]

// ---------------------------------------------------------------- 基础状态
const canvasRef = ref(null)
const importInputRef = ref(null)
let lf = null
let suppressDirty = false
let savedSnapshot = '' // 最近一次加载/保存的 DSL 快照，用于准确判断 dirty
let lastLoadedKey = ''

const flows = ref([])
const currentKey = ref('')
const currentMeta = reactive({ name: '', version: null, role_type_key: 'memorial', description: '' })
const loadingFlows = ref(false)
const loadError = ref('')
const dirty = ref(false)
const counts = reactive({ nodes: 0, edges: 0 })
const undoAble = ref(false)
const redoAble = ref(false)
const zoomPercent = ref(100)
const miniMapVisible = ref(true)
const selectionMode = ref(false)

const drawerVisible = ref(false)
const drawerMode = ref('node') // node | edge
const drawerSize = computed(() =>
  drawerMode.value === 'node' && form.nodeType === 'llm_generate' ? 560 : 420)
const selectedNodeId = ref('')
const selectedEdgeId = ref('')
const form = reactive({ id: '', nodeType: '', label: '', config: {} })
const edgeForm = reactive({ id: '', source: '', target: '', label: '' })
const currentDef = computed(() => NODE_DEF_MAP[form.nodeType] || { label: form.nodeType, icon: 'Share', bg: '#f1f5f9', color: '#64748b', desc: '' })
const defsByGroup = (group) => NODE_DEFS.filter((d) => d.group === group)
const otherNodes = computed(() => {
  if (!lf) return []
  return lf.getGraphRawData().nodes
    .filter((n) => n.id !== form.id)
    .map((n) => ({ id: n.id, label: n.properties.label || nodeLabel(n.properties.nodeType) }))
})

const validation = reactive({ checked: false, errors: [], warnings: [], sourceLabel: '' })
const validating = ref(false)

// ---------------------------------------------------------------- 画布初始化
function currentDsl() {
  return graphToDsl(lf.getGraphRawData(), 1)
}
function markDirty() {
  if (!suppressDirty && lf) {
    dirty.value = JSON.stringify(currentDsl()) !== savedSnapshot
  }
  syncCounts()
}
function syncCounts() {
  if (!lf) return
  const g = lf.getGraphRawData()
  counts.nodes = g.nodes.length
  counts.edges = g.edges.length
}

function initCanvas() {
  lf = new LogicFlow({
    container: canvasRef.value,
    grid: { size: 20, visible: true, type: 'dot', config: { color: '#dbe3ee', thickness: 1 } },
    background: { backgroundColor: '#f8fafc' },
    edgeType: 'polyline',
    adjustEdge: true,
    textEdit: false,
    history: true,
    keyboard: {
      enabled: true,
      shortcuts: [
        { keys: ['del'], callback: () => { deleteSelected(); return false } },
        { keys: ['ctrl + shift + z', 'cmd + shift + z'], callback: () => { lf.redo(); return false } },
        { keys: ['ctrl + s', 'cmd + s'], callback: () => { if (currentKey.value) openSave(); return false } }
      ]
    },
    style: {
      baseEdge: { stroke: '#94a3b8', strokeWidth: 1.6 },
      edgeText: { color: '#475569', fontSize: 12, background: { fill: '#f8fafc' } },
      anchor: { fill: '#fff', stroke: '#94a3b8', r: 5 },
      outline: { stroke: '#409eff', strokeWidth: 1.5, strokeDasharray: '4 3' },
      nodeSelected: { outline: { stroke: '#409eff' } }
    },
    plugins: [MiniMap, Menu, SelectionSelect],
    pluginsOptions: {
      miniMap: {
        width: 210, height: 150, showEdge: true,
        isShowHeader: true, headerTitle: '小地图', isShowCloseIcon: false,
        rightPosition: 12, bottomPosition: 12
      }
    }
  })
  registerFlowNode(lf)

  lf.extension.menu.setMenuConfig({
    nodeMenu: [
      { text: '配置节点', callback: (node) => openNodeDrawer(node.id) },
      { text: '复制节点', callback: (node) => cloneNodeById(node.id) },
      { text: '删除节点', callback: (node) => { lf.deleteNode(node.id); afterDelete(node.id) } }
    ],
    edgeMenu: [
      { text: '编辑标签', callback: (edge) => openEdgeDrawer(edge.id) },
      { text: '删除连线', callback: (edge) => { lf.deleteEdge(edge.id); afterDelete(edge.id) } }
    ],
    graphMenu: [
      { text: '适应画布', callback: () => fitView() },
      { text: '自动布局', callback: () => applyAutoLayout() }
    ],
    selectionMenu: [
      { text: '删除选中', callback: () => deleteSelected() }
    ]
  })

  lf.on('node:click', ({ data }) => openNodeDrawer(data.id))
  lf.on('edge:click', ({ data }) => openEdgeDrawer(data.id))
  lf.on('blank:click', () => {
    selectedNodeId.value = ''
    selectedEdgeId.value = ''
    drawerVisible.value = false
  })
  lf.on('node:add', markDirty)
  lf.on('node:dnd-add', markDirty)
  lf.on('edge:add', ({ data }) => {
    markDirty()
    // condition 连出边自动带上未绑定的分支名标签
    const src = lf.getNodeModelById(data.sourceNodeId)
    if (src && src.properties.nodeType === 'condition') {
      const branches = (src.properties.config && src.properties.config.branches) || []
      const free = branches.find((b) => !b.target)
      if (free && !data.text) lf.updateText(data.id, free.label || free.name)
    }
  })
  lf.on('node:delete', ({ data }) => afterDelete(data.id))
  lf.on('edge:delete', ({ data }) => afterDelete(data.id))
  lf.on('node:dragend', markDirty)
  lf.on('history:change', ({ data }) => {
    undoAble.value = !!data.undoAble
    redoAble.value = !!data.redoAble
    markDirty()
    // 撤销/重做后选中元素可能已不存在
    if (selectedNodeId.value && !lf.getNodeModelById(selectedNodeId.value)) {
      selectedNodeId.value = ''
      drawerVisible.value = false
    }
    if (selectedEdgeId.value && !lf.getEdgeModelById(selectedEdgeId.value)) {
      selectedEdgeId.value = ''
      drawerVisible.value = false
    }
  })
  lf.on('graph:transform', ({ transform }) => {
    if (transform && transform.SCALE_X) zoomPercent.value = Math.round(transform.SCALE_X * 100)
  })
  lf.on('connection:not-allowed', ({ msg }) => {
    if (msg) ElMessage.warning(msg)
  })

  renderDsl(DEFAULT_DSL, { fit: true, clean: true })
  // MiniMap 插件默认不显示，需手动 show
  if (lf.extension.miniMap) lf.extension.miniMap.show()
}

function renderDsl(dsl, { fit = false, clean = false } = {}) {
  suppressDirty = true
  lf.render(dslToGraph(dsl))
  syncCounts()
  selectedNodeId.value = ''
  selectedEdgeId.value = ''
  drawerVisible.value = false
  validation.checked = false
  if (clean) {
    savedSnapshot = JSON.stringify(currentDsl())
    dirty.value = false
  }
  // render 触发的 history:change 是异步 debounce 的，稍后再放开 dirty 标记
  setTimeout(() => { suppressDirty = false }, 250)
  if (fit) nextTick(() => fitView())
}

function afterDelete(id) {
  markDirty()
  if (selectedNodeId.value === id || selectedEdgeId.value === id) {
    selectedNodeId.value = ''
    selectedEdgeId.value = ''
    drawerVisible.value = false
  }
}

// ---------------------------------------------------------------- 流程加载/新建/保存
async function loadFlows(selectFirst = true) {
  loadingFlows.value = true
  loadError.value = ''
  try {
    flows.value = (await listFlows()).items || []
    if (selectFirst && flows.value.length && !currentKey.value) {
      currentKey.value = flows.value[0].key
      await loadFlowDetail(currentKey.value)
    } else if (!flows.value.length) {
      loadError.value = '后端暂无流程，画布为内置默认流程示例；点「新建流程」可创建并保存。'
    }
  } catch (e) {
    flows.value = []
    loadError.value = `流程列表加载失败：${e.message}。画布为内置默认流程示例，可先编辑，恢复后保存。`
  } finally {
    loadingFlows.value = false
  }
}

async function loadFlowDetail(key) {
  try {
    const detail = await getFlow(key)
    const dsl = detail.dsl || { version: 1, nodes: detail.nodes || [], edges: detail.edges || [] }
    Object.assign(currentMeta, {
      name: detail.name || key,
      version: detail.version ?? null,
      role_type_key: detail.role_type_key || 'memorial',
      description: detail.description || ''
    })
    renderDsl(dsl, { fit: true, clean: true })
    lastLoadedKey = key
  } catch (e) {
    ElMessage.warning(`流程详情加载失败：${e.message}`)
  }
}

async function onSelectFlow(key) {
  if (!key) return
  if (dirty.value) {
    try {
      await ElMessageBox.confirm('当前画布有未保存修改，切换流程将丢弃，继续？', '未保存修改', { type: 'warning' })
    } catch (_) {
      currentKey.value = lastLoadedKey
      return
    }
  }
  await loadFlowDetail(key)
}

const createVisible = ref(false)
const creating = ref(false)
const createForm = reactive({ key: '', name: '', role_type_key: 'memorial', template: 'default', changelog: '' })
async function createNewFlow() {
  if (!createForm.key.trim() || !createForm.name.trim()) return ElMessage.warning('Key 与名称必填')
  creating.value = true
  try {
    const dsl = createForm.template === 'default' ? clone(DEFAULT_DSL)
      : createForm.template === 'current' ? currentDsl()
        : { version: 1, nodes: [{ id: 'n_input', type: 'input_moderation', config: {} }], edges: [] }
    const check = localValidate(dsl)
    if (!check.valid) {
      showValidation(check, '本地校验')
      return ElMessage.error('初始画布校验未通过，请先修正标红节点')
    }
    const r = await createFlow({
      key: createForm.key.trim(), name: createForm.name.trim(),
      role_type_key: createForm.role_type_key || 'memorial',
      dsl, publish: true, changelog: createForm.changelog || '初始版本'
    })
    ElMessage.success(`流程已创建（v${r.version ?? 1}）`)
    createVisible.value = false
    currentKey.value = createForm.key.trim()
    await loadFlows(false)
    await loadFlowDetail(currentKey.value)
  } catch (_) { /* 拦截器已提示 */ } finally {
    creating.value = false
  }
}

const saveVisible = ref(false)
const saving = ref(false)
const saveForm = reactive({ name: '', changelog: '', publish: true })
function openSave() {
  saveForm.name = currentMeta.name || ''
  saveForm.changelog = ''
  saveForm.publish = true
  saveVisible.value = true
}
async function saveFlowVersion() {
  const dsl = currentDsl()
  // 先本地 + 后端校验：后端保存校验失败返回 422 且 detail 为对象，前端拦截器只展示通用信息，
  // 故保存前用 validate 接口把错误定位到节点。
  const local = localValidate(dsl)
  if (!local.valid) {
    showValidation(local, '本地校验')
    saveVisible.value = false
    return ElMessage.error('校验未通过，已定位到出错节点，请修正后再保存')
  }
  saving.value = true
  try {
    const backend = await validateFlow(dsl).catch(() => null)
    if (backend && !backend.valid) {
      showValidation({
        errors: mapBackendErrors(backend.errors, dsl.nodes.map((n) => n.id)),
        warnings: mapBackendErrors(backend.warnings, dsl.nodes.map((n) => n.id))
      }, '后端校验')
      saveVisible.value = false
      return ElMessage.error('后端校验未通过，已定位到出错节点')
    }
    const r = await saveFlow(currentKey.value, {
      name: saveForm.name || currentMeta.name,
      role_type_key: currentMeta.role_type_key,
      description: currentMeta.description || undefined,
      dsl, publish: saveForm.publish, changelog: saveForm.changelog || undefined
    })
    currentMeta.version = r.version ?? currentMeta.version
    currentMeta.name = r.name || saveForm.name
    savedSnapshot = JSON.stringify(dsl)
    dirty.value = false
    saveVisible.value = false
    ElMessage.success(`已保存为 v${r.version ?? ''}${saveForm.publish ? ' 并发布' : '（草稿）'}`)
    if (r.validation && r.validation.warnings && r.validation.warnings.length) {
      showValidation({ errors: [], warnings: mapBackendErrors(r.validation.warnings, dsl.nodes.map((n) => n.id)) }, '后端校验')
    }
    loadFlows(false)
  } catch (_) { /* 拦截器已提示 */ } finally {
    saving.value = false
  }
}

// ---------------------------------------------------------------- 节点库 / 编辑操作
function newNodeConfig(def, x, y) {
  const ids = new Set(lf.getGraphRawData().nodes.map((n) => n.id))
  return {
    id: uniqueNodeId(def.type, ids),
    type: FLOW_NODE_TYPE,
    x, y,
    properties: { nodeType: def.type, label: def.label, config: def.defaultConfig(), status: '' }
  }
}
function onPaletteMouseDown(e, def) {
  if (e.button !== 0 || !lf) return
  lf.dnd.startDrag(newNodeConfig(def, 0, 0))
}
function addNodeAtCenter(def) {
  const rect = canvasRef.value.getBoundingClientRect()
  const point = lf.getPointByClient(rect.left + rect.width / 2, rect.top + rect.height / 2)
  const pos = point.canvasOverlayPosition || { x: 300, y: 200 }
  const offset = (counts.nodes % 5) * 28
  const node = lf.addNode(newNodeConfig(def, pos.x + offset, pos.y + offset))
  openNodeDrawer(node.id)
  lf.selectElementById(node.id)
}
function cloneNodeById(id) {
  const cloned = lf.cloneNode(id)
  if (cloned) {
    markDirty()
    openNodeDrawer(cloned.id)
  }
}
function cloneSelectedNode() {
  if (selectedNodeId.value) cloneNodeById(selectedNodeId.value)
}
function deleteSelected() {
  const selected = lf.getSelectElements()
  const nodeIds = (selected.nodes || []).map((n) => n.id)
  const edgeIds = (selected.edges || []).map((e) => e.id)
  if (!nodeIds.length && !edgeIds.length) {
    if (selectedNodeId.value) nodeIds.push(selectedNodeId.value)
    if (selectedEdgeId.value) edgeIds.push(selectedEdgeId.value)
  }
  edgeIds.forEach((id) => lf.deleteEdge(id))
  nodeIds.forEach((id) => lf.deleteNode(id))
  selectedNodeId.value = ''
  selectedEdgeId.value = ''
  drawerVisible.value = false
  markDirty()
}

function zoomBy(zoomIn) {
  lf.zoom(zoomIn)
}
function fitView() {
  if (lf) lf.fitView(40, 40)
}
function applyAutoLayout() {
  const dsl = currentDsl()
  const pos = autoLayoutPositions(dsl.nodes, dsl.edges)
  for (const n of dsl.nodes) {
    const p = pos.get(n.id)
    const model = lf.getNodeModelById(n.id)
    if (model && p) model.move(p.x - model.x, p.y - model.y)
  }
  markDirty()
  fitView()
}
function toggleMiniMap() {
  miniMapVisible.value = !miniMapVisible.value
  const miniMap = lf.extension.miniMap
  if (miniMap) {
    if (miniMapVisible.value) miniMap.show()
    else miniMap.hide()
  }
}
function toggleSelection() {
  selectionMode.value = !selectionMode.value
  const sel = lf.extension.selectionSelect
  if (!sel) return
  if (selectionMode.value) sel.openSelectionSelect()
  else sel.closeSelectionSelect()
}

// ---------------------------------------------------------------- 状态高亮 / 定位
function setNodeStatus(nodeId, status) {
  if (lf.getNodeModelById(nodeId)) lf.setProperties(nodeId, { status })
}
function clearStatuses() {
  for (const n of lf.getGraphRawData().nodes) {
    if (n.properties.status) setNodeStatus(n.id, '')
  }
}
function locateNode(nodeId) {
  if (!nodeId || !lf.getNodeModelById(nodeId)) return
  lf.focusOn(nodeId)
  lf.selectElementById(nodeId)
  openNodeDrawer(nodeId)
}

// ---------------------------------------------------------------- 校验
function showValidation(result, sourceLabel) {
  clearStatuses()
  for (const w of result.warnings || []) if (w.nodeId) setNodeStatus(w.nodeId, 'warning')
  for (const e of result.errors || []) if (e.nodeId) setNodeStatus(e.nodeId, 'error')
  validation.errors = result.errors || []
  validation.warnings = result.warnings || []
  validation.sourceLabel = sourceLabel
  validation.checked = true
  const firstError = validation.errors.find((e) => e.nodeId)
  if (firstError) lf.focusOn(firstError.nodeId)
}
async function validateAll() {
  const dsl = currentDsl()
  const local = localValidate(dsl)
  validating.value = true
  try {
    const backend = await validateFlow(dsl)
    const nodeIds = dsl.nodes.map((n) => n.id)
    // 后端结果为准，本地补充检查（格式/limit/孤立节点等）合并展示
    const backendErrors = mapBackendErrors(backend.errors, nodeIds)
    const extraErrors = local.errors.filter(
      (e) => !backendErrors.some((b) => b.message === e.message))
    const backendWarnings = mapBackendErrors(backend.warnings, nodeIds)
    const extraWarnings = local.warnings.filter(
      (w) => !backendWarnings.some((b) => b.message === w.message))
    showValidation(
      { errors: [...backendErrors, ...extraErrors], warnings: [...backendWarnings, ...extraWarnings] },
      '后端 validate + 本地补充')
    if (!validation.errors.length) ElMessage.success('校验通过')
  } catch (e) {
    showValidation(local, `本地校验（后端校验不可用：${e.message}）`)
    if (local.valid) ElMessage.warning('本地校验通过，但后端校验接口不可用')
  } finally {
    validating.value = false
  }
}

// ---------------------------------------------------------------- 抽屉表单
function normalizeFormConfig(nodeType, config) {
  const cfg = clone(config || {})
  delete cfg._ui
  const def = NODE_DEF_MAP[nodeType]
  const merged = { ...(def ? def.defaultConfig() : {}), ...cfg }
  if (nodeType === 'condition') {
    merged.branches = (merged.branches || []).map((b) => {
      const m = String(b.condition || '').match(/^(\w+)\s*(==|!=)\s*'([^']*)'/)
      return {
        name: b.name || '', label: b.label || b.name || '', condition: b.condition || '',
        target: b.target || '',
        _field: m ? m[1] : 'mode', _op: m ? m[2] : '==', _value: m ? m[3] : 'normal'
      }
    })
  }
  if ((nodeType === 'memory_retrieve' || nodeType === 'knowledge_retrieve') && merged.min_score === undefined) {
    merged.min_score = 0
  }
  if (nodeType === 'llm_generate') {
    if (merged.temperature === undefined) merged.temperature = 0.7
    if (merged.max_tokens === undefined) merged.max_tokens = 1024
  }
  if (nodeType === 'memory_write' && !merged.strategy) merged.strategy = 'candidate'
  return merged
}

function openNodeDrawer(nodeId) {
  const model = lf.getNodeModelById(nodeId)
  if (!model) return
  selectedNodeId.value = nodeId
  selectedEdgeId.value = ''
  drawerMode.value = 'node'
  form.id = nodeId
  form.nodeType = model.properties.nodeType
  form.label = model.properties.label || nodeLabel(form.nodeType)
  form.config = normalizeFormConfig(form.nodeType, model.properties.config)
  drawerVisible.value = true
  if (form.nodeType === 'llm_generate') {
    loadPrompts(false).then(() => resetPromptDraft())
  }
}
function openEdgeDrawer(edgeId) {
  const model = lf.getEdgeModelById(edgeId)
  if (!model) return
  selectedEdgeId.value = edgeId
  selectedNodeId.value = ''
  drawerMode.value = 'edge'
  edgeForm.id = edgeId
  edgeForm.source = model.sourceNodeId
  edgeForm.target = model.targetNodeId
  edgeForm.label = (model.text && model.text.value) || ''
  drawerVisible.value = true
}
function onDrawerClose() {
  // 抽屉关闭不清除画布选中，便于继续删除/复制
}

function cleanConfigForSave() {
  const cfg = clone(form.config)
  if (form.nodeType === 'condition' && Array.isArray(cfg.branches)) {
    cfg.branches = cfg.branches.map(({ _field, _op, _value, ...rest }) => rest)
  }
  // 与默认值相同的预留字段也保留，运营意图可见；仅去掉空 focus_intents
  if (Array.isArray(cfg.focus_intents) && !cfg.focus_intents.length) delete cfg.focus_intents
  return cfg
}

function applyNodeForm() {
  const model = lf.getNodeModelById(selectedNodeId.value)
  if (!model) return
  // 节点 ID 改名
  const newId = (form.id || '').trim()
  if (newId && newId !== selectedNodeId.value) {
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(newId)) {
      ElMessage.warning('节点 ID 只能包含字母、数字、下划线，且不能以数字开头')
      form.id = selectedNodeId.value
      return
    }
    if (lf.getNodeModelById(newId)) {
      ElMessage.warning(`节点 ID ${newId} 已存在`)
      form.id = selectedNodeId.value
      return
    }
    lf.changeNodeId(selectedNodeId.value, newId)
    selectedNodeId.value = newId
    lf.selectElementById(newId)
  }
  lf.setProperties(selectedNodeId.value, {
    label: form.label || nodeLabel(form.nodeType),
    config: cleanConfigForSave()
  })
  markDirty()
}
function applyEdgeLabel() {
  if (selectedEdgeId.value) {
    lf.updateText(selectedEdgeId.value, edgeForm.label)
    markDirty()
  }
}

// condition 分支
function branchValueOptions(branch) {
  const field = CONDITION_FIELD_OPTIONS.find((f) => f.value === branch._field)
  return field ? field.values : []
}
function syncBranchCondition(branch) {
  branch.condition = `${branch._field} ${branch._op} '${branch._value}'`
  if (!branch.name) branch.name = branch._value
  applyNodeForm()
}
function onBranchFieldChange(branch) {
  branch._value = branchValueOptions(branch)[0] || ''
  syncBranchCondition(branch)
}
function onBranchTargetChange(branch) {
  applyNodeForm()
  // 同步画布连线：目标已连则更新标签，未连则自动连线
  if (!branch.target || branch.target === form.id) return
  const edges = lf.getGraphRawData().edges
  const existing = edges.find((e) => e.sourceNodeId === form.id && e.targetNodeId === branch.target)
  if (existing) {
    lf.updateText(existing.id, branch.label || branch.name)
  } else {
    lf.addEdge({
      type: 'polyline', sourceNodeId: form.id, targetNodeId: branch.target,
      text: branch.label || branch.name || undefined
    })
  }
  markDirty()
}
function addBranch() {
  form.config.branches.push({
    name: '', label: '', condition: "mode == 'normal'", target: '',
    _field: 'mode', _op: '==', _value: 'normal'
  })
  applyNodeForm()
}
function removeBranch(i) {
  form.config.branches.splice(i, 1)
  applyNodeForm()
}

// ---------------------------------------------------------------- 提示词引用与模板
const prompts = ref([])
const promptsLoading = ref(false)
const promptDraft = ref('')
const promptLoadedContent = ref('')
const promptChangelog = ref('')
const promptPublish = ref(false)
const promptSaving = ref(false)
const promptErrors = ref([])
const promptDirty = computed(() => promptDraft.value !== promptLoadedContent.value)

function activePromptVersion(p) {
  if (!p) return null
  return (p.versions || []).find((v) => v.id === p.active_version_id) || null
}
const selectedPrompt = computed(() => {
  const refValue = form.config.prompt_ref || ''
  const key = refValue.replace(/^prompt:\/\//, '')
  return prompts.value.find((p) => p.key === key) || null
})
async function loadPrompts(force) {
  if (promptsLoading.value || (prompts.value.length && !force)) return
  promptsLoading.value = true
  try {
    prompts.value = (await listPrompts()).items || []
  } catch (e) {
    prompts.value = []
    ElMessage.warning(`提示词列表加载失败：${e.message}`)
  } finally {
    promptsLoading.value = false
  }
}
function resetPromptDraft() {
  const p = selectedPrompt.value
  const version = activePromptVersion(p) || (p && p.versions && p.versions[p.versions.length - 1])
  promptLoadedContent.value = (version && version.content) || ''
  promptDraft.value = promptLoadedContent.value
  promptChangelog.value = ''
}
async function onPromptRefChange() {
  if (promptDirty.value) {
    try {
      await ElMessageBox.confirm('模板内容有未保存修改，切换引用将丢弃，继续？', '未保存修改', { type: 'warning' })
    } catch (_) {
      // 回滚到原引用
      const model = lf.getNodeModelById(selectedNodeId.value)
      form.config.prompt_ref = model.properties.config.prompt_ref
      return
    }
  }
  applyNodeForm()
  await loadPrompts(false)
  resetPromptDraft()
}
async function savePromptVersion() {
  const p = selectedPrompt.value
  if (!p || promptErrors.value.length) return
  promptSaving.value = true
  try {
    const v = await createPromptVersion(p.id, {
      content: promptDraft.value,
      changelog: promptChangelog.value || undefined,
      publish: promptPublish.value
    })
    ElMessage.success(`已保存为提示词 v${v.version}${promptPublish.value ? ' 并发布' : '（草稿）'}`)
    await loadPrompts(true)
    resetPromptDraft()
  } catch (_) { /* 拦截器已提示 */ } finally {
    promptSaving.value = false
  }
}

// ---------------------------------------------------------------- 导入 / 导出
function onImportExport(command) {
  if (command === 'export') exportJson()
  else if (command === 'import') importInputRef.value && importInputRef.value.click()
  else if (command === 'copy') copyDsl()
}
function exportJson() {
  const payload = {
    key: currentKey.value || undefined,
    name: currentMeta.name || undefined,
    dsl: currentDsl()
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${(currentKey.value || 'flow').replace(/[^\w-]+/g, '_')}.json`
  a.click()
  URL.revokeObjectURL(url)
}
async function copyDsl() {
  try {
    await navigator.clipboard.writeText(JSON.stringify(currentDsl(), null, 2))
    ElMessage.success('DSL 已复制到剪贴板')
  } catch (_) {
    ElMessage.warning('复制失败，请用导出 JSON')
  }
}
async function onImportFile(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  try {
    const text = await file.text()
    const dsl = normalizeImported(JSON.parse(text))
    if (dirty.value) {
      await ElMessageBox.confirm('导入将覆盖当前画布（未保存修改会丢弃），继续？', '导入 JSON', { type: 'warning' })
    }
    renderDsl(dsl, { fit: true })
    dirty.value = true
    const check = localValidate(dsl)
    showValidation(check, '本地校验（导入后）')
    ElMessage.success(check.valid ? '导入成功，校验通过' : '导入成功，但校验未通过，已定位出错节点')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error(`导入失败：${err.message || err}`)
  }
}

// ---------------------------------------------------------------- 试运行（前端模拟）
const runVisible = ref(false)
const runText = ref(RUN_SAMPLES[0])
const running = ref(false)
const runResult = ref(null)
const visibleTraces = ref([])
let runTimer = null

function openRun() {
  runVisible.value = true
}
function traceTagType(status) {
  return { ok: 'success', error: 'danger', blocked: 'danger', skipped: 'info', running: 'primary' }[status] || 'info'
}
function traceStatusText(status) {
  return { ok: '完成', error: '错误', blocked: '已拦截', skipped: '跳过', running: '执行中' }[status] || status
}
function stopRunAnimation() {
  if (runTimer) {
    clearInterval(runTimer)
    runTimer = null
  }
  running.value = false
}
async function runSimulation() {
  if (!runText.value.trim()) return ElMessage.warning('请输入示例文本')
  const dsl = currentDsl()
  // 先走后端 validate，校验不过不模拟
  const local = localValidate(dsl)
  if (!local.valid) {
    showValidation(local, '本地校验')
    runVisible.value = false
    return ElMessage.error('校验未通过，已定位到出错节点，请修正后再试运行')
  }
  try {
    const backend = await validateFlow(dsl)
    if (!backend.valid) {
      showValidation({
        errors: mapBackendErrors(backend.errors, dsl.nodes.map((n) => n.id)),
        warnings: mapBackendErrors(backend.warnings, dsl.nodes.map((n) => n.id))
      }, '后端校验')
      runVisible.value = false
      return ElMessage.error('后端校验未通过，已定位到出错节点')
    }
  } catch (_) {
    ElMessage.warning('后端校验接口不可用，仅按本地校验结果模拟')
  }
  stopRunAnimation()
  clearStatuses()
  const result = simulateFlow(dsl, runText.value)
  runResult.value = result
  visibleTraces.value = []
  running.value = true
  let i = 0
  const step = () => {
    if (i > 0) {
      const prev = result.traces[i - 1]
      setNodeStatus(prev.nodeId, prev.status)
    }
    if (i >= result.traces.length) {
      stopRunAnimation()
      return
    }
    const trace = result.traces[i]
    setNodeStatus(trace.nodeId, 'running')
    visibleTraces.value = [...result.traces.slice(0, i + 1)]
    i += 1
  }
  step()
  runTimer = setInterval(step, 420)
}

// ---------------------------------------------------------------- 生命周期
onMounted(async () => {
  await nextTick()
  initCanvas()
  loadFlows(true)
  loadPrompts(false)
})
onBeforeUnmount(() => {
  stopRunAnimation()
  if (lf) lf.destroy()
})
</script>

<style scoped>
.flow-page { display: flex; flex-direction: column; gap: 10px; }
.flow-topbar, .flow-toolbar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  background: #fff; border: 1px solid #e4e7ed; border-radius: 8px; padding: 10px 14px;
}
.flow-toolbar { padding: 8px 14px; }
.spacer { flex: 1; }
.zoom-label { display: inline-flex; align-items: center; padding: 0 8px; font-size: 13px; color: #606266; min-width: 52px; justify-content: center; }
.flow-alert { margin: 0; }

.flow-body { display: flex; gap: 10px; align-items: stretch; }
.flow-palette {
  flex: none; width: 216px; background: #fff; border: 1px solid #e4e7ed; border-radius: 8px;
  padding: 12px; overflow-y: auto;
  height: calc(100vh - 252px); min-height: 520px; box-sizing: border-box;
}
.palette-group { margin-bottom: 14px; }
.palette-group-title { font-size: 12px; font-weight: 600; color: #909399; margin-bottom: 8px; }
.palette-item {
  display: flex; align-items: center; gap: 10px; padding: 8px; margin-bottom: 6px;
  border: 1px solid #ebeef5; border-radius: 8px; cursor: grab; user-select: none; background: #fff;
}
.palette-item:hover { border-color: #c6e2ff; background: #f5faff; }
.palette-item:active { cursor: grabbing; }
.palette-icon {
  flex: none; width: 32px; height: 32px; border-radius: 8px;
  display: inline-flex; align-items: center; justify-content: center; font-size: 16px;
}
.palette-text { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.palette-name { font-size: 14px; font-weight: 600; color: #303133; }
.palette-type { font-size: 11px; color: #a8abb2; font-family: ui-monospace, Menlo, Consolas, monospace; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.palette-add { flex: none; }
.palette-tip { font-size: 12px; line-height: 1.7; color: #a8abb2; border-top: 1px dashed #ebeef5; padding-top: 10px; }

.flow-canvas-wrap {
  flex: 1; min-width: 0; position: relative;
  background: #f8fafc; border: 1px solid #e4e7ed; border-radius: 8px; overflow: hidden;
  height: calc(100vh - 252px); min-height: 520px;
}
.flow-canvas { position: absolute; inset: 0; }
.validation-bar {
  position: absolute; left: 12px; right: 238px; bottom: 12px; z-index: 20;
  max-height: 38%; display: flex; flex-direction: column;
  background: rgba(255, 255, 255, 0.97); border: 1px solid #e4e7ed; border-radius: 8px;
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.12); padding: 10px 14px;
}
.validation-bar.has-error { border-color: #fca5a5; }
.validation-bar.is-ok { border-color: #86efac; }
.validation-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 14px; }
.validation-list { overflow-y: auto; margin-top: 6px; display: flex; flex-direction: column; gap: 4px; }
.validation-item {
  text-align: left; border: none; background: transparent; cursor: pointer;
  font-size: 13px; padding: 4px 8px; border-radius: 4px; color: #303133;
}
.validation-item:hover:not(:disabled) { background: #f5f7fa; }
.validation-item:disabled { cursor: default; }
.validation-item.is-error { color: #b91c1c; }
.validation-item.is-warning { color: #b45309; }
.locate-hint { margin-left: 8px; font-size: 12px; color: #409eff; }

.drawer-head { display: flex; align-items: center; gap: 10px; margin-bottom: 6px; }
.drawer-title { font-size: 16px; font-weight: 600; line-height: 1.4; }
.drawer-title .muted { font-size: 12px; font-weight: 400; font-family: ui-monospace, Menlo, Consolas, monospace; }
.drawer-desc { color: #909399; font-size: 13px; line-height: 1.6; margin: 4px 0 14px; }
.drawer-alert { margin-bottom: 12px; }
.field-note { color: #a8abb2; font-size: 12px; line-height: 1.7; margin: 8px 0 0; }
.field-inline-note { color: #a8abb2; font-size: 12px; margin-left: 10px; }
.branch-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; margin: 12px 0 8px; }
.branch-card { border: 1px solid #ebeef5; border-radius: 8px; padding: 10px; margin-bottom: 10px; background: #fafbfc; }
.branch-row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; }
.branch-target-label { flex: none; font-size: 13px; color: #606266; }
.branch-cond { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: #64748b; }
.prompt-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 4px; }
.prompt-save-form { margin-top: 14px; }
.config-json {
  background: #f5f7fa; border: 1px solid #ebeef5; border-radius: 6px; padding: 10px 12px;
  font-size: 12px; line-height: 1.6; overflow: auto; max-height: 220px; margin: 0;
}

.run-input-row { display: flex; gap: 10px; align-items: flex-start; }
.run-samples { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin: 10px 0 4px; }
.run-sample { cursor: pointer; }
.run-result { margin-top: 14px; }
.run-summary { display: flex; gap: 8px; margin-bottom: 14px; }
.run-timeline { max-height: 340px; overflow-y: auto; padding-left: 4px; }
.run-trace-title {
  border: none; background: transparent; cursor: pointer; padding: 0;
  font-size: 14px; font-weight: 600; color: #303133; display: inline-flex; gap: 8px; align-items: center;
}
.run-trace-detail { color: #606266; font-size: 13px; line-height: 1.6; margin-top: 2px; }
.run-reply { background: #f5f7fa; border: 1px solid #ebeef5; border-radius: 8px; padding: 12px 14px; line-height: 1.7; }
</style>
