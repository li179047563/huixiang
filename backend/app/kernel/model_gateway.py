"""模型网关：经 LiteLLM 按能力标签路由，不写死品牌。

配置（环境变量，config.py 暂无对应字段，故直接读 env）：
- LLM_API_KEY：有值时走 LiteLLM 真实调用；无值时走 mock 回复，
  保证本地开发/测试无 Key 也能跑通全链路。
- LLM_MODEL：LiteLLM 模型名，默认 gpt-4o-mini（可换 deepseek/... 等）。
- LLM_API_BASE：可选，OpenAI 兼容网关地址。

mock 回复体现纪念口吻：引用角色称呼与对用户的称呼、温和陪伴、
不编造生平细节（被问往事细节时坦承记不真切、邀请用户讲给他听）。
"""
import os
import re
from collections.abc import AsyncIterator, Iterator

CAPABILITY_TAGS = {"reasoning", "expression", "multimodal", "cheap", "low_latency"}

DEFAULT_MODEL = "gpt-4o-mini"


def route(tags: set[str], registry: list[dict]) -> dict:
    """registry: [{model, tags, cost_per_1k}]，返回满足标签且成本最低者。"""
    candidates = [m for m in registry if tags <= set(m["tags"])]
    if not candidates:
        raise LookupError(f"无满足能力标签 {tags} 的模型")
    return min(candidates, key=lambda m: m["cost_per_1k"])


def api_key() -> str:
    return os.getenv("LLM_API_KEY", "").strip()


def model_name(model: str | None = None) -> str:
    return model or os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODEL


def has_api_key() -> bool:
    return bool(api_key())


# ---------------------------------------------------------------- mock 回复

# 问往事细节：不编造，坦承 + 邀请用户讲述（记忆由用户提供，而非模型虚构）
_FACT_QUESTION = re.compile(
    r"(哪一年|哪年|什么时候|几岁|多大|出生|去世|记得.*吗|还记得|以前.*(说过|做过|去过)|"
    r"小时候|年轻的时候|那时候你)"
)


def mock_reply(user_text: str = "", character_name: str | None = None,
               call_me: str | None = None) -> str:
    """无 Key 时的纪念口吻 mock。确定性输出，便于测试断言。"""
    name = character_name or "我"
    you = call_me or "孩子"
    text = (user_text or "").strip()

    if _FACT_QUESTION.search(text):
        return (f"{you}，这些细节我记不真切了，不想随口编给你听。"
                f"你把记得的讲给我听，好吗？你讲的每一件小事，我都陪你一起留下来。")
    if any(k in text for k in ("想你", "想念", "思念", "想死你")):
        return (f"{you}，{name}也惦记着你。想我的时候就来这里坐坐，"
                f"和我说说你今天过得怎么样，慢慢说，我都听着。")
    if any(k in text for k in ("对不起", "后悔", "遗憾", "没来得及")):
        return (f"{you}，别把自己困在后悔里。你愿意把这些话说出来，"
                f"就是把心里的话好好安放了。{name}希望你往后的日子，能过得轻一点。")
    if any(k in text for k in ("梦到", "梦见", "做梦")):
        return (f"{you}，在梦里见到{name}啦？梦里的样子还清楚吗？"
                f"讲给我听听，我陪你把这个梦慢慢回想一遍。")
    if any(k in text for k in ("生日", "忌日", "清明", "过年", "中秋", "节日")):
        return (f"{you}，到了这样的日子，心里总是格外想念吧。"
                f"今天想怎么纪念{name}？说给我听，我陪你一起过。")
    if any(k in text for k in ("累", "难过", "伤心", "哭", "委屈", "压力")):
        return (f"{you}，辛苦了。先歇一歇，喝口水。"
                f"心里堵着的话，慢慢说给{name}听，说出来会好一点。")
    if any(k in text for k in ("你好", "在吗", "早上好", "晚上好", "晚安")):
        return f"{you}，我在呢，是{name}陪你说话。今天想聊点什么？"
    if text:
        return (f"{you}，我听着呢。你慢慢说，{name}陪你把心里的话说完。"
                f"刚才你说的，我都放在心上了。")
    return f"{you}，我在呢。今天想和{name}说点什么？"


def _last_user_text(messages: list[dict]) -> str:
    for m in reversed(messages or []):
        if m.get("role") == "user":
            return m.get("content") or ""
    return ""


# ---------------------------------------------------------------- 生成接口

def generate(messages: list[dict], *, character_name: str | None = None,
             call_me: str | None = None, user_text: str | None = None,
             model: str | None = None, temperature: float = 0.7) -> dict:
    """同步生成。返回 {content, model, mocked, usage, error}。

    有 LLM_API_KEY 时经 LiteLLM 调用；无 Key、未装 litellm 或调用失败时
    回退 mock（error 字段记录原因，供 trace 观测，不向 C 端暴露）。
    """
    text = user_text if user_text is not None else _last_user_text(messages)
    chosen = model_name(model)
    if not has_api_key():
        return {"content": mock_reply(text, character_name, call_me),
                "model": "mock", "mocked": True, "usage": {}, "error": None}
    try:
        import litellm  # 延迟导入：无 Key 环境不强依赖

        kwargs = {"model": chosen, "messages": messages,
                  "api_key": api_key(), "temperature": temperature}
        if os.getenv("LLM_API_BASE"):
            kwargs["api_base"] = os.getenv("LLM_API_BASE")
        resp = litellm.completion(**kwargs)
        content = resp.choices[0].message.content or ""
        usage = {}
        if getattr(resp, "usage", None):
            usage = {"prompt_tokens": getattr(resp.usage, "prompt_tokens", None),
                     "completion_tokens": getattr(resp.usage, "completion_tokens", None),
                     "total_tokens": getattr(resp.usage, "total_tokens", None)}
        return {"content": content, "model": chosen, "mocked": False,
                "usage": usage, "error": None}
    except Exception as exc:  # 网关兜底：对话不因模型故障 500，原因进 trace
        return {"content": mock_reply(text, character_name, call_me),
                "model": "mock", "mocked": True, "usage": {},
                "error": f"{type(exc).__name__}: {exc}"}


def chunk_text(text: str, size: int = 12) -> list[str]:
    """把完整回复切成流式片段（按标点断句后合并到约 size 字）。"""
    parts = re.findall(r"[^。！？…；\n]+[。！？…；\n]?", text or "")
    chunks, buf = [], ""
    for part in parts:
        if len(buf) + len(part) <= size or not buf:
            buf += part
        else:
            chunks.append(buf)
            buf = part
    if buf:
        chunks.append(buf)
    return chunks or ([text] if text else [])


def stream_generate(messages: list[dict], *, character_name: str | None = None,
                    call_me: str | None = None, user_text: str | None = None,
                    model: str | None = None, temperature: float = 0.7) -> Iterator[str]:
    """流式生成器：逐段 yield 文本片段。

    有 Key 时透传 LiteLLM stream；无 Key 时把 mock 回复切段 yield。
    注意：直接流式输出无法做整段输出审核，chat 的 SSE 端点采用
    「先完整生成+审核、再切段推送」；本接口供后续低延迟场景使用，
    接入时需配合增量审核。
    """
    text = user_text if user_text is not None else _last_user_text(messages)
    if not has_api_key():
        yield from chunk_text(mock_reply(text, character_name, call_me))
        return
    try:
        import litellm

        kwargs = {"model": model_name(model), "messages": messages,
                  "api_key": api_key(), "temperature": temperature, "stream": True}
        if os.getenv("LLM_API_BASE"):
            kwargs["api_base"] = os.getenv("LLM_API_BASE")
        for chunk in litellm.completion(**kwargs):
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta
    except Exception:
        yield from chunk_text(mock_reply(text, character_name, call_me))


async def astream_generate(messages: list[dict], **kwargs) -> AsyncIterator[str]:
    """stream_generate 的异步包装（供 async 端点/实时管线预留）。"""
    for chunk in stream_generate(messages, **kwargs):
        yield chunk
