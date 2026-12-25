"""轻量流程引擎：节点清单与执行骨架。
画布/步骤列表保存为 DSL，运行时按序执行；模型节点引用提示词注册中心。"""
from dataclasses import dataclass, field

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
    ids = {n.id for n in wf.nodes}
    for n in wf.nodes:
        if n.type not in NODE_TYPES:
            errors.append(f"未知节点类型 {n.type}")
        if n.type == "llm_generate" and "prompt_ref" not in n.config:
            errors.append(f"节点 {n.id} 缺少 prompt_ref 引用")
    for a, b in wf.edges:
        if a not in ids or b not in ids:
            errors.append(f"边 {a}->{b} 引用了不存在的节点")
    return errors
