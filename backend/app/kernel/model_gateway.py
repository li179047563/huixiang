"""模型网关：经 LiteLLM 按能力标签路由，不写死品牌。"""
CAPABILITY_TAGS = {"reasoning", "expression", "multimodal", "cheap", "low_latency"}

def route(tags: set[str], registry: list[dict]) -> dict:
    """registry: [{model, tags, cost_per_1k}]，返回满足标签且成本最低者。"""
    candidates = [m for m in registry if tags <= set(m["tags"])]
    if not candidates:
        raise LookupError(f"无满足能力标签 {tags} 的模型")
    return min(candidates, key=lambda m: m["cost_per_1k"])
