"""对话链路数据模型：会话/消息/链路追踪 + 提示词与流程的版本化注册表。

约定（与 entities.py 一致）：
- 主键为 uuid 字符串，时间带时区；
- JSON 一律用 Text 存（*_json 字段），用 json_dumps/json_loads 读写，
  保证 sqlite/PostgreSQL 行为一致，后续可平滑迁移到 JSONB；
- 记忆与知识库内容不对 C 端展示，traces 仅后台观测用，不经 chat API 返回。
本模块由 app.api.chat 在 import 时引入，从而注册到 Base.metadata，
main.py 的 create_all 即可建表（生产改 Alembic 迁移）。
"""
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def json_dumps(obj) -> str:
    return json.dumps(obj if obj is not None else {}, ensure_ascii=False)


def json_loads(text: str | None, default=None):
    if not text:
        return {} if default is None else default
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return {} if default is None else default


class Conversation(Base):
    """一次与某个纪念角色的会话。mode=care 表示已切情绪关怀模式。"""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    character_id: Mapped[str] = mapped_column(ForeignKey("role_instances.id"), index=True)
    title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mode: Mapped[str] = mapped_column(String(16), default="normal")  # normal / care
    status: Mapped[str] = mapped_column(String(16), default="active")  # active / archived
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    user = relationship("User")
    character = relationship("RoleInstance")
    messages = relationship("Message", back_populates="conversation",
                            cascade="all, delete-orphan", order_by="Message.created_at")
    traces = relationship("Trace", back_populates="conversation")


class Message(Base):
    """会话消息。content_type 预留 voice（语音消息，content 存转写文本）。"""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))  # user / assistant / system
    content: Mapped[str] = mapped_column(Text, default="")
    content_type: Mapped[str] = mapped_column(String(16), default="text")  # text / voice
    audio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mode: Mapped[str] = mapped_column(String(16), default="normal")  # normal / care / blocked
    moderation_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    conversation = relationship("Conversation", back_populates="messages")


class Trace(Base):
    """流程引擎每一步的执行记录（后台观测/排障，不对 C 端展示）。"""

    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("conversations.id"), nullable=True, index=True)
    message_id: Mapped[str | None] = mapped_column(
        ForeignKey("messages.id"), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    character_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    node_id: Mapped[str] = mapped_column(String(64))
    node_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default="ok")  # ok/skipped/blocked/error
    input_json: Mapped[str] = mapped_column(Text, default="{}")
    output_json: Mapped[str] = mapped_column(Text, default="{}")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    conversation = relationship("Conversation", back_populates="traces")


class PromptTemplate(Base):
    """提示词模板（注册中心条目）。key 形如 memorial/reply，节点以 prompt://<key> 引用。"""

    __tablename__ = "prompt_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    # 五层之一：safety / role_type / instance / scene / memory
    layer: Mapped[str] = mapped_column(String(32), index=True)
    role_type_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 当前生效版本 id（不设 FK 避免与 prompt_versions 循环依赖，服务层保证一致性）
    active_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    versions = relationship("PromptVersion", back_populates="template",
                            cascade="all, delete-orphan", order_by="PromptVersion.version")


class PromptVersion(Base):
    """提示词版本：draft -> published -> archived，发布/回滚只切换生效指针。"""

    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("template_id", "version", name="uq_prompt_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    template_id: Mapped[str] = mapped_column(ForeignKey("prompt_templates.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    variables_json: Mapped[str] = mapped_column(Text, default="[]")  # 模板声明的变量名列表
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft/published/archived
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    template = relationship("PromptTemplate", back_populates="versions")


class WorkflowRecord(Base):
    """流程定义（画布/步骤列表的注册条目），key 形如 memorial/default。"""

    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    role_type_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    versions = relationship("WorkflowVersion", back_populates="workflow",
                            cascade="all, delete-orphan", order_by="WorkflowVersion.version")


class WorkflowVersion(Base):
    """流程版本：dsl_json 存节点/边 DSL，发布/回滚方式与提示词一致。"""

    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "version", name="uq_workflow_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    dsl_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft/published/archived
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    workflow = relationship("WorkflowRecord", back_populates="versions")


__all__ = [
    "Conversation", "Message", "Trace",
    "PromptTemplate", "PromptVersion",
    "WorkflowRecord", "WorkflowVersion",
    "json_dumps", "json_loads",
]
