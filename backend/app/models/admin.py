"""B 端管理后台自有表：内容监管事件 / 评测集 / 评测运行 / 系统设置。

注意：本模块由 app.api.admin 导入，从而在 main 的 create_all 之前
注册到 Base.metadata；admin 路由依赖里也会防御式地补建这几张表
（checkfirst），保证单独挂载 admin 路由时也能工作。
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ModerationEvent(Base):
    """内容监管事件：输入/输出审核命中后落一条，运营在后台处理。

    status: pending（待处理）/ approved（通过）/ blocked（拦截）/ escalated（转人工）
    action: 审核引擎的原始动作，如 pass / block / care_mode / manual_review
    excerpt: 命中片段（截断保存）；列表接口只返回脱敏版，详情才返回原文。
    history_json: 处理动作审计轨迹（JSON 数组字符串）。
    """

    __tablename__ = "moderation_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    source: Mapped[str] = mapped_column(String(16), default="input")  # input / output
    category: Mapped[str] = mapped_column(String(64), default="general")  # crisis / abuse / ...
    severity: Mapped[str] = mapped_column(String(16), default="medium")  # low/medium/high
    action: Mapped[str] = mapped_column(String(32), default="manual_review")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    character_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    handler: Mapped[str | None] = mapped_column(String(64), nullable=True)
    handle_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    history_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvalSuite(Base):
    """评测集：cases_json 为用例数组（见 admin 内置用例格式）。"""

    __tablename__ = "eval_suites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    role_type_key: Mapped[str] = mapped_column(String(64), default="memorial")
    cases_json: Mapped[str] = mapped_column(Text, default="[]")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class EvalRun(Base):
    """评测运行记录：当前为 mock 运行（规则判定），results_json 存逐用例结果。"""

    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    suite_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(16), default="completed")  # running/completed/failed
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, default=0.0)
    results_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SystemSetting(Base):
    """系统设置 / 功能开关：key-value，value 以 JSON 字符串保存。

    含 realtime_voice / realtime_video 开关（默认关）。
    流程画布、提示词的防御式兜底存储也借用本表（key 带前缀区分）。
    """

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, default="null")
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
