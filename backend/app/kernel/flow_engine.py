"""轻量流程引擎：DSL 校验 + 按序执行 9 类节点，每步记录 trace。

画布/步骤列表保存为 DSL（workflows/workflow_versions 表，dsl_json），
运行时按节点顺序执行；llm_generate 节点以 prompt:// 引用提示词注册中心。
节点实现多为 mock（意图关键词分类、记忆/知识检索空结果、工具未启用），
接口保持稳定，后续逐个替换为真实实现。

默认纪念型流程：
input_moderation -> intent -> memory_retrieve -> knowledge_retrieve
-> condition（关怀/拦截分支）-> llm_generate -> tool_call
-> output_moderation -> memory_write
危机输入在 condition 处切关怀模式，llm_generate 改走关怀回复模板，
不做角色扮演式回应；违规输入直接拦截回复。
"""
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.kernel import memory as memory_service
from app.kernel import model_gateway, moderation, prompt_registry
from app.models.chat import WorkflowRecord, WorkflowVersion, json_dumps, json_loads

NODE_TYPES = ["input_moderation", "intent", "memory_retrieve", "knowledge_retrieve",
              "llm_generate", "tool_call", "condition", "output_moderation", "memory_write"]


@dataclass
class Node:
    id: str
    type: str
    config: dict = field(default_factory=dict)  # llm_generate: {"prompt_ref": "prompt://memorial/reply"}


@dataclass
class Workflow:
    version: int
    nodes: list[Node]
    edges: list[tuple[str, str]]


def validate(wf: Workflow) -> list[str]:
    errors = []
    if not wf.nodes:
        errors.append("流程至少需要一个节点")
    ids = [n.id for n in wf.nodes]
    if len(ids) != len(set(ids)):
        errors.append("节点 id 重复")
    id_set = set(ids)
    for n in wf.nodes:
        if n.type not in NODE_TYPES:
            errors.append(f"未知节点类型 {n.type}")
        if n.type == "llm_generate" and "prompt_ref" not in n.config:
            errors.append(f"节点 {n.id} 缺少 prompt_ref 引用")
        if n.type == "tool_call" and "tools" in n.config \
                and not isinstance(n.config["tools"], list):
            errors.append(f"节点 {n.id} 的 tools 配置必须是列表")
    for a, b in wf.edges:
        if a not in id_set or b not in id_set:
            errors.append(f"边 {a}->{b} 引用了不存在的节点")
    return errors


# ---------------------------------------------------------------- DSL 互转

def workflow_to_dsl(wf: Workflow) -> dict:
    return {
        "version": wf.version,
        "nodes": [{"id": n.id, "type": n.type, "config": n.config} for n in wf.nodes],
        "edges": [[a, b] for a, b in wf.edges],
    }


def workflow_from_dsl(dsl: dict) -> Workflow:
    nodes = [Node(id=n["id"], type=n["type"], config=n.get("config") or {})
             for n in dsl.get("nodes", [])]
    edges = [(e[0], e[1]) for e in dsl.get("edges", []) if len(e) == 2]
    return Workflow(version=int(dsl.get("version", 1)), nodes=nodes, edges=edges)


def validate_dsl(dsl: dict) -> list[str]:
    try:
        wf = workflow_from_dsl(dsl)
    except (KeyError, TypeError, ValueError) as exc:
        return [f"DSL 结构不合法: {exc}"]
    return validate(wf)


def default_workflow() -> Workflow:
    """内置纪念型默认流程，覆盖全部 9 类节点。"""
    specs = [
        ("n_input", "input_moderation", {}),
        ("n_intent", "intent", {}),
        ("n_memory", "memory_retrieve", {"limit": 5}),
        ("n_knowledge", "knowledge_retrieve", {"limit": 5}),
        ("n_condition", "condition", {"care_on_crisis": True, "block_on_violation": True}),
        ("n_llm", "llm_generate", {"prompt_ref": "prompt://memorial/reply"}),
        ("n_tool", "tool_call", {"tools": []}),  # MVP 未启用任何工具
        ("n_output", "output_moderation", {}),
        ("n_write", "memory_write", {}),
    ]
    nodes = [Node(id=i, type=t, config=c) for i, t, c in specs]
    edges = [(specs[i][0], specs[i + 1][0]) for i in range(len(specs) - 1)]
    return Workflow(version=1, nodes=nodes, edges=edges)


def default_dsl() -> dict:
    return workflow_to_dsl(default_workflow())


# ------------------------------------------------------- 流程注册表（版本化）

def seed_default_workflow(db: Session) -> WorkflowRecord:
    """幂等种子：memorial/default 流程 v1 并发布。"""
    existing = db.query(WorkflowRecord).filter_by(key="memorial/default").first()
    if existing:
        return existing
    record = WorkflowRecord(key="memorial/default", name="纪念型·默认对话流程",
                            role_type_key="memorial",
                            description="审核/意图/记忆/知识/条件/生成/工具/输出审核/记忆写入")
    db.add(record)
    db.flush()
    version = WorkflowVersion(workflow_id=record.id, version=1,
                              dsl_json=json_dumps(default_dsl()), status="published",
                              changelog="初始版本", created_by="seed",
                              published_at=datetime.now(timezone.utc))
    db.add(version)
    db.flush()
    record.active_version_id = version.id
    db.commit()
    db.refresh(record)
    return record


def get_active_workflow(db: Session | None, key: str = "memorial/default") -> Workflow | None:
    """取注册表中生效流程；无记录/DSL 不合法时返回 None（调用方回退默认流程）。"""
    if db is None:
        return None
    record = db.query(WorkflowRecord).filter_by(key=key, is_active=True).first()
    if not record or not record.active_version_id:
        return None
    version = db.get(WorkflowVersion, record.active_version_id)
    if not version:
        return None
    dsl = json_loads(version.dsl_json, default={})
    if validate_dsl(dsl):
        return None
    return workflow_from_dsl(dsl)


def publish_workflow_version(db: Session, key: str, dsl: dict,
                             changelog: str | None = None,
                             created_by: str | None = None) -> WorkflowVersion:
    """校验并发布新流程版本（旧生效版本转 archived）；key 不存在则新建。"""
    errors = validate_dsl(dsl)
    if errors:
        raise ValueError(f"流程 DSL 校验失败: {errors}")
    record = db.query(WorkflowRecord).filter_by(key=key).first()
    if not record:
        record = WorkflowRecord(key=key, name=key)
        db.add(record)
        db.flush()
    next_no = max([v.version for v in record.versions], default=0) + 1
    for v in record.versions:
        if v.status == "published":
            v.status = "archived"
    version = WorkflowVersion(workflow_id=record.id, version=next_no,
                              dsl_json=json_dumps(dsl), status="published",
                              changelog=changelog, created_by=created_by,
                              published_at=datetime.now(timezone.utc))
    db.add(version)
    db.flush()
    record.active_version_id = version.id
    db.commit()
    db.refresh(version)
    return version


def rollback_workflow(db: Session, key: str, to_version: int) -> WorkflowVersion:
    record = db.query(WorkflowRecord).filter_by(key=key).first()
    if not record:
        raise LookupError(f"流程不存在: {key}")
    target = next((v for v in record.versions if v.version == to_version), None)
    if not target:
        raise LookupError(f"流程 {key} 不存在版本 v{to_version}")
    for v in record.versions:
        if v.status == "published" and v.id != target.id:
            v.status = "archived"
    target.status = "published"
    target.published_at = datetime.now(timezone.utc)
    record.active_version_id = target.id
    db.commit()
    db.refresh(target)
    return target


# ---------------------------------------------------------------- 执行上下文

@dataclass
class FlowContext:
    user_text: str
    db: Session | None = None
    user: object | None = None
    character: object | None = None
    conversation: object | None = None
    history: list[dict] = field(default_factory=list)  # [{role, content}]
    scene: str = "日常陪伴聊天"
    mode: str = "normal"  # normal / care / blocked
    intent: str | None = None
    emotion: str | None = None
    memory_context: str = ""
    knowledge_context: str = ""
    system_prompt: str = ""
    reply: str = ""
    mocked: bool | None = None
    model: str | None = None
    usage: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    traces: list[dict] = field(default_factory=list)

    @property
    def character_id(self) -> str | None:
        return getattr(self.character, "id", None) if self.character else None

    @property
    def character_name(self) -> str | None:
        return getattr(self.character, "name", None) if self.character else None

    @property
    def call_me(self) -> str | None:
        return getattr(self.character, "call_me", None) if self.character else None


# ---------------------------------------------------------------- 节点实现
# 每个 handler 返回 output dict；"_status" 可指定 ok/skipped/blocked。

def _node_input_moderation(node: Node, ctx: FlowContext) -> dict:
    result = moderation.check_input(ctx.user_text)
    ctx.meta["input_moderation"] = result
    if result["action"] == "block":
        ctx.mode = "blocked"
        ctx.reply = moderation.BLOCK_REPLY
        return {**result, "_status": "blocked"}
    if result["action"] == "care_mode":
        ctx.mode = "care"
    return result


_INTENT_RULES = [
    ("crisis", ("不想活", "自杀", "结束生命", "活不下去")),
    ("grief", ("想你", "想念", "难过", "伤心", "哭", "忌日", "清明")),
    ("memory_recall", ("记得", "以前", "小时候", "那时候", "梦到", "梦见")),
    ("greeting", ("你好", "在吗", "早上好", "晚上好", "晚安")),
    ("question", ("？", "?", "为什么", "怎么", "什么")),
]


def _node_intent(node: Node, ctx: FlowContext) -> dict:
    """意图识别 mock：关键词分类，后续换模型分类。"""
    if ctx.mode == "care":
        ctx.intent, ctx.emotion = "crisis", "distressed"
    else:
        ctx.intent = next((name for name, kws in _INTENT_RULES
                           if any(k in ctx.user_text for k in kws)), "daily_chat")
        ctx.emotion = "grieving" if ctx.intent == "grief" else "calm"
    return {"intent": ctx.intent, "emotion": ctx.emotion, "mocked": True}


def _node_memory_retrieve(node: Node, ctx: FlowContext) -> dict:
    if ctx.mode != "normal":
        return {"_status": "skipped", "reason": f"mode={ctx.mode}"}
    items = memory_service.retrieve_memories(
        ctx.db, ctx.character_id, ctx.user_text, limit=node.config.get("limit", 5))
    ctx.memory_context = "\n".join(items)
    # trace 只记数量/长度，记忆内容不对 C 端展示、也不进 trace 明文
    return {"count": len(items), "chars": len(ctx.memory_context), "mocked": True}


def _node_knowledge_retrieve(node: Node, ctx: FlowContext) -> dict:
    if ctx.mode != "normal":
        return {"_status": "skipped", "reason": f"mode={ctx.mode}"}
    items = memory_service.retrieve_knowledge(
        ctx.db, ctx.character_id, ctx.user_text, limit=node.config.get("limit", 5))
    ctx.knowledge_context = "\n".join(items)
    return {"count": len(items), "chars": len(ctx.knowledge_context), "mocked": True}


def _node_condition(node: Node, ctx: FlowContext) -> dict:
    """分支判定：危机 -> 关怀模式；违规 -> 拦截；否则正常生成。"""
    branch = {"care": "care_mode", "blocked": "blocked"}.get(ctx.mode, "normal_generate")
    ctx.meta["branch"] = branch
    return {"branch": branch, "mode": ctx.mode}


def _node_llm_generate(node: Node, ctx: FlowContext) -> dict:
    if ctx.mode == "blocked":
        return {"_status": "skipped", "reason": "input_blocked"}
    if ctx.mode == "care":
        # 关怀模式：停角色扮演，走关怀模板（不调用模型）
        ctx.reply = moderation.care_reply(ctx.call_me)
        ctx.mocked, ctx.model = True, "care_template"
        return {"mode": "care", "model": ctx.model, "mocked": True}
    ctx.system_prompt = prompt_registry.assemble_layers(
        ctx.db, ctx.character, scene=ctx.scene,
        memory_context=ctx.memory_context, knowledge_context=ctx.knowledge_context)
    # 节点 prompt_ref 指向的模板作为生成指令附在 system 末尾（引用可独立版本化）
    ref_content = prompt_registry.resolve_prompt_ref(ctx.db, node.config["prompt_ref"])
    if ref_content:
        variables = prompt_registry.character_variables(ctx.character, scene=ctx.scene)
        ctx.system_prompt += "\n\n【生成指令】\n" + prompt_registry.render(ref_content, variables)
    messages = prompt_registry.build_chat_messages(ctx.system_prompt, ctx.history, ctx.user_text)
    result = model_gateway.generate(
        messages, character_name=ctx.character_name,
        call_me=ctx.call_me, user_text=ctx.user_text)
    ctx.reply = result["content"]
    ctx.mocked, ctx.model, ctx.usage = result["mocked"], result["model"], result["usage"]
    return {"mode": "normal", "model": ctx.model, "mocked": ctx.mocked,
            "prompt_ref": node.config.get("prompt_ref"),
            "system_prompt_chars": len(ctx.system_prompt),
            "error": result.get("error")}


def _node_tool_call(node: Node, ctx: FlowContext) -> dict:
    tools = node.config.get("tools") or []
    if not tools or ctx.mode != "normal":
        return {"_status": "skipped", "tools": tools, "reason": "no_tools_enabled"}
    # mock：工具未真实接入，仅回占位结果
    return {"tools": tools, "results": {t: None for t in tools}, "mocked": True}


def _node_output_moderation(node: Node, ctx: FlowContext) -> dict:
    if not ctx.reply:
        return {"_status": "skipped", "reason": "empty_reply"}
    ctx.reply, result = moderation.safe_output(ctx.reply, ctx.character_name)
    ctx.meta["output_moderation"] = result
    status = "blocked" if result["action"] == "block" else "ok"
    return {**result, "_status": status}


def _node_memory_write(node: Node, ctx: FlowContext) -> dict:
    if ctx.mode != "normal":
        # 关怀/拦截轮次不写入长期记忆，避免把危机内容沉淀为角色记忆
        return {"_status": "skipped", "reason": f"mode={ctx.mode}"}
    result = memory_service.write_memory_candidate(
        ctx.db, ctx.character_id, ctx.user_text, ctx.reply)
    return result


NODE_HANDLERS = {
    "input_moderation": _node_input_moderation,
    "intent": _node_intent,
    "memory_retrieve": _node_memory_retrieve,
    "knowledge_retrieve": _node_knowledge_retrieve,
    "condition": _node_condition,
    "llm_generate": _node_llm_generate,
    "tool_call": _node_tool_call,
    "output_moderation": _node_output_moderation,
    "memory_write": _node_memory_write,
}


def _trace_input(node: Node, ctx: FlowContext) -> dict:
    base = {"mode": ctx.mode, "intent": ctx.intent}
    if node.type == "input_moderation":
        base["text"] = ctx.user_text[:500]
    if node.type == "llm_generate":
        base["prompt_ref"] = node.config.get("prompt_ref")
        base["history_turns"] = len(ctx.history)
    return base


def execute(wf: Workflow, ctx: FlowContext) -> FlowContext:
    """按 DSL 节点顺序执行，每步写入 ctx.traces；单节点异常记录后终止并兜底回复。"""
    errors = validate(wf)
    if errors:
        raise ValueError(f"流程校验失败: {errors}")
    for node in wf.nodes:
        started = time.perf_counter()
        trace = {"node_id": node.id, "node_type": node.type, "status": "ok",
                 "input": _trace_input(node, ctx), "output": {}, "error": None}
        try:
            output = dict(NODE_HANDLERS[node.type](node, ctx) or {})
            trace["status"] = output.pop("_status", "ok")
            trace["output"] = output
        except Exception as exc:  # 记录后终止，回复兜底，保证对话不 500
            trace["status"] = "error"
            trace["error"] = f"{type(exc).__name__}: {exc}"
            ctx.meta["flow_error"] = trace["error"]
            trace["duration_ms"] = int((time.perf_counter() - started) * 1000)
            ctx.traces.append(trace)
            break
        trace["duration_ms"] = int((time.perf_counter() - started) * 1000)
        ctx.traces.append(trace)
    if not ctx.reply:
        ctx.reply = moderation.care_reply(ctx.call_me) if ctx.mode == "care" \
            else "我听着呢，你慢慢说。"
    return ctx
