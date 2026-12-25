"""计费与声音资产模型（新建表，不改 entities.py）。

包含：orders（会员订单）、usage_records（额度用量流水）、
voice_assets（声音样本/克隆音色/TTS 合成结果）、
authorization_records（声音克隆授权记录）。

注意：本模块需被 import 后 Base.metadata 才包含这些表；
api/membership.py 与 api/voice.py 已 import 注册。
生产环境请用 Alembic 迁移建表，勿依赖 create_all。
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def _id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Order(Base):
    """会员购买订单。provider=wechat_pay 为真实微信支付，mock 为无商户号时的模拟。"""

    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    out_trade_no: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    tier: Mapped[str] = mapped_column(String(16))  # member / premium
    period: Mapped[str] = mapped_column(String(16), default="month")  # month / year
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    amount_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    # pending / paid / closed / failed
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    provider: Mapped[str] = mapped_column(String(32), default="mock")  # mock / wechat_pay
    provider_trade_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_callback_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class UsageRecord(Base):
    """额度用量流水。

    kind: chat（条）/ voice_seconds（秒，ASR+TTS 共用）/ knowledge_bytes（字节，存量型）。
    period_key 为计费周期 YYYY-MM（Asia/Shanghai）；knowledge_bytes 按全量累计，
    删除知识时以负数 amount 冲减。
    """

    __tablename__ = "usage_records"
    __table_args__ = (Index("ix_usage_user_kind_period", "user_id", "kind", "period_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    unit: Mapped[str] = mapped_column(String(16), default="count")
    period_key: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    ref_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthorizationRecord(Base):
    """声音克隆授权记录：克隆逝者/亲人声音前必须有有效的授权声明。"""

    __tablename__ = "authorization_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    character_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    subject_name: Mapped[str] = mapped_column(String(64))  # 被克隆者称呼，如：妈妈
    relation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scope: Mapped[str] = mapped_column(String(32), default="voice_clone")
    statement: Mapped[str] = mapped_column(Text)  # 授权声明原文
    # self_declaration（本人/家属声明）/ written_consent（书面同意，后续）
    method: Mapped[str] = mapped_column(String(32), default="self_declaration")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active/revoked
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VoiceAsset(Base):
    """声音资产。

    kind=sample  上传样本；kind=clone 克隆音色；kind=tts 合成结果。
    status: uploaded / qc_passed / qc_failed / cloning / ready / failed。
    合成结果带水印且不可导出（exportable 恒为 False），只允许站内播放。
    """

    __tablename__ = "voice_assets"
    __table_args__ = (Index("ix_voice_user_kind_status", "user_id", "kind", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    character_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # sample / clone / tts
    status: Mapped[str] = mapped_column(String(16), default="uploaded", index=True)
    # 对象存储引用，如 cos://bucket/key；mock 时为 mock://...。不对 C 端直接下发（TTS）。
    storage_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 质检结果 JSON：时长/噪音/单人检测等字段（mock 时带 mock=true）
    qc_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(String(32), default="mock")
    provider_voice_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sample_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    authorization_id: Mapped[str | None] = mapped_column(
        ForeignKey("authorization_records.id"), nullable=True
    )
    clone_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # TTS 合成文本（仅 kind=tts）
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    watermark: Mapped[bool] = mapped_column(Boolean, default=True)
    exportable: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
