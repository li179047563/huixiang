"""对话 API：会话创建/列表、发送消息（JSON）、SSE 流式回复、历史消息。

链路：鉴权（current_user）-> 校验角色/会话归属 -> 额度钩子 ->
流程引擎执行（审核/意图/记忆/知识/条件/生成/工具/输出审核/记忆写入）
-> 落 message 与 trace。记忆、知识库与 trace 不对 C 端返回。

import app.models.chat 是为了把会话/消息等表注册到 Base.metadata，
main.py 的 create_all 才能建表（勿删）。
"""
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models.chat as chat_models  # noqa: F401  注册表到 Base.metadata
from app.core.deps import current_user
from app.db import get_db
from app.kernel import flow_engine, model_gateway, prompt_registry
from app.models import RoleInstance, User
from app.models.chat import Conversation, Message, Trace, json_dumps

router = APIRouter()


# ---------------------------------------------------------------- 入参/出参
# schemas.py 不在本模块可改范围内，故入参模型就近定义。

class ConversationIn(BaseModel):
    character_id: str = Field(min_length=1)
    title: str | None = Field(default=None, max_length=128)


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    content_type: str = "text"  # text / voice（voice 时 content 为 ASR 转写）
    audio_url: str | None = None


def _conv_out(c: Conversation) -> dict:
    return {
        "id": c.id, "character_id": c.character_id, "title": c.title,
        "mode": c.mode, "status": c.status,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
    }


def _msg_out(m: Message) -> dict:
    return {
        "id": m.id, "conversation_id": m.conversation_id, "role": m.role,
        "content": m.content, "content_type": m.content_type,
        "audio_url": m.audio_url, "mode": m.mode,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


# ---------------------------------------------------------------- 额度钩子

def check_chat_quota(db: Session, user: User, character: RoleInstance) -> None:
    """额度检查钩子：当前默认放行。

    已接入会员额度：按三级权益扣减 chat 额度，超限 403。
    注意不在情绪峰值弹付费由前端控制，后端只返回额度错误。
    """
    from app.services.entitlement import QuotaExceeded, consume_quota
    try:
        consume_quota(db, user, "chat", 1)
    except QuotaExceeded:
        raise HTTPException(403, "本月对话额度已用完，升级会员可继续聊")


# ---------------------------------------------------------------- 归属校验

def _owned_character(db: Session, user: User, character_id: str) -> RoleInstance:
    character = db.query(RoleInstance).filter_by(
        id=character_id, owner_id=user.id, is_deleted=False).first()
    if not character:
        # 不区分不存在/他人角色，避免越权探测
        raise HTTPException(status_code=404, detail="角色不存在")
    return character


def _owned_conversation(db: Session, user: User, conversation_id: str) -> Conversation:
    conversation = db.query(Conversation).filter_by(
        id=conversation_id, user_id=user.id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")
    return conversation


# ---------------------------------------------------------------- 会话接口

@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationIn, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    character = _owned_character(db, user, body.character_id)
    conversation = Conversation(user_id=user.id, character_id=character.id,
                                title=body.title)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return _conv_out(conversation)


@router.get("/conversations")
def list_conversations(character_id: str | None = Query(default=None),
                       db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    q = db.query(Conversation).filter_by(user_id=user.id, status="active")
    if character_id:
        q = q.filter_by(character_id=character_id)
    rows = q.order_by(Conversation.updated_at.desc()).all()
    return [_conv_out(c) for c in rows]


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    return _conv_out(_owned_conversation(db, user, conversation_id))


@router.get("/conversations/{conversation_id}/messages")
def list_messages(conversation_id: str,
                  limit: int = Query(default=50, ge=1, le=200),
                  offset: int = Query(default=0, ge=0),
                  db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    conversation = _owned_conversation(db, user, conversation_id)
    rows = (db.query(Message).filter_by(conversation_id=conversation.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .offset(offset).limit(limit).all())
    return [_msg_out(m) for m in rows]


# ---------------------------------------------------------------- 发送消息

def _ensure_seeds(db: Session) -> None:
    """惰性种子内置提示词/流程（幂等）；并发撞唯一键时回滚忽略。"""
    try:
        prompt_registry.seed_default_templates(db)
        flow_engine.seed_default_workflow(db)
    except IntegrityError:
        db.rollback()


def _run_chat(db: Session, user: User, conversation: Conversation,
              body: MessageIn) -> tuple[Message, Message, flow_engine.FlowContext]:
    """执行一轮对话并落库：用户消息、助手回复、每步 trace。"""
    character = _owned_character(db, user, conversation.character_id)
    check_chat_quota(db, user, character)
    _ensure_seeds(db)

    history_rows = (db.query(Message).filter_by(conversation_id=conversation.id)
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(20).all())[::-1]
    history = [{"role": m.role, "content": m.content} for m in history_rows]

    user_message = Message(conversation_id=conversation.id, role="user",
                           content=body.content, content_type=body.content_type,
                           audio_url=body.audio_url)
    db.add(user_message)
    db.flush()

    workflow = flow_engine.get_active_workflow(db) or flow_engine.default_workflow()
    ctx = flow_engine.execute(workflow, flow_engine.FlowContext(
        user_text=body.content, db=db, user=user, character=character,
        conversation=conversation, history=history))

    input_action = (ctx.meta.get("input_moderation") or {}).get("action")
    user_message.mode = ctx.mode
    user_message.moderation_action = input_action

    assistant_message = Message(
        conversation_id=conversation.id, role="assistant", content=ctx.reply,
        mode=ctx.mode,
        moderation_action=(ctx.meta.get("output_moderation") or {}).get("action"),
        token_count=(ctx.usage or {}).get("total_tokens"),
        meta_json=json_dumps({"intent": ctx.intent, "model": ctx.model,
                              "mocked": ctx.mocked}))
    db.add(assistant_message)
    db.flush()

    for trace in ctx.traces:
        db.add(Trace(conversation_id=conversation.id,
                     message_id=assistant_message.id,
                     user_id=user.id, character_id=character.id,
                     node_id=trace["node_id"], node_type=trace["node_type"],
                     status=trace["status"],
                     input_json=json_dumps(trace["input"]),
                     output_json=json_dumps(trace["output"]),
                     duration_ms=trace["duration_ms"], error=trace["error"]))

    conversation.mode = ctx.mode
    conversation.last_message_at = datetime.now(timezone.utc)
    if not conversation.title:
        conversation.title = body.content[:30]
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    return user_message, assistant_message, ctx


@router.post("/conversations/{conversation_id}/messages")
def send_message(conversation_id: str, body: MessageIn,
                 db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    conversation = _owned_conversation(db, user, conversation_id)
    user_message, assistant_message, ctx = _run_chat(db, user, conversation, body)
    return {
        "conversation_id": conversation.id,
        "mode": ctx.mode,  # normal / care / blocked，前端据此切换关怀 UI
        "reply": ctx.reply,
        "user_message": _msg_out(user_message),
        "assistant_message": _msg_out(assistant_message),
    }


@router.post("/conversations/{conversation_id}/messages/stream")
def send_message_stream(conversation_id: str, body: MessageIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    """SSE 流式回复：event=meta|delta|done，data 为 JSON。

    先完整生成并过输出审核，再切段推送（保证身份披露/危险内容
    不会以流式片段提前泄出）；真实低延迟流式见
    model_gateway.stream_generate，需配合增量审核后接入。
    """
    conversation = _owned_conversation(db, user, conversation_id)
    user_message, assistant_message, ctx = _run_chat(db, user, conversation, body)

    def events():
        yield _sse("meta", {"conversation_id": conversation.id, "mode": ctx.mode,
                            "user_message_id": user_message.id})
        for chunk in model_gateway.chunk_text(ctx.reply):
            yield _sse("delta", {"content": chunk})
        yield _sse("done", {"assistant_message_id": assistant_message.id,
                            "mode": ctx.mode, "reply": ctx.reply})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
