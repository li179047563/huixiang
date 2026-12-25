"""记忆与知识库服务（mock 实现）。

记忆与知识库不对 C 端展示，仅后台与运行时注入使用；用户只编辑
自己填写的角色信息。当前为 mock：检索返回空、写入只生成候选记录
（带置信度）不落库。后续接入 PostgreSQL/pgvector 向量检索与
Celery 异步抽取时，保持以下函数签名不变。
"""
from sqlalchemy.orm import Session


def retrieve_memories(db: Session | None, character_id: str | None,
                      query: str, limit: int = 5) -> list[str]:
    """按相关性检索角色长期记忆片段。mock：暂无记忆表，返回空列表。"""
    return []


def retrieve_knowledge(db: Session | None, character_id: str | None,
                       query: str, limit: int = 5) -> list[str]:
    """检索角色知识库片段。mock：暂无知识库表，返回空列表。"""
    return []


def write_memory_candidate(db: Session | None, character_id: str | None,
                           user_text: str, assistant_text: str) -> dict:
    """从一轮对话生成记忆候选（mock：不落库，仅回候选供 trace 观测）。

    后续实现：异步抽取事实/偏好/事件，带置信度写入记忆表，
    低置信度进后台审核队列，绝不对 C 端展示。
    """
    text = (user_text or "").strip()
    if not text:
        return {"queued": False, "reason": "empty", "mocked": True}
    return {
        "queued": True,
        "mocked": True,
        "character_id": character_id,
        "candidate": text[:200],
        "confidence": 0.5,  # mock 置信度
        "source": "chat_turn",
    }
