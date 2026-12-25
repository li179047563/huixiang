import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

def _id(): return str(uuid.uuid4())
def _now(): return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    openid: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    nickname: Mapped[str | None] = mapped_column(String(64), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    characters = relationship("RoleInstance", back_populates="owner")

class RoleType(Base):
    """角色类型：约束包（身份/模型/工具/流程/记忆/成本）。MVP 内置 memorial。"""
    __tablename__ = "role_types"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    key: Mapped[str] = mapped_column(String(64), unique=True)  # memorial / tutor / companion
    name: Mapped[str] = mapped_column(String(64))
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class RoleInstance(Base):
    """纪念角色：只存用户填写的信息；记忆与知识库在后台表，不对 C 端展示。"""
    __tablename__ = "role_instances"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role_type_key: Mapped[str] = mapped_column(String(64), default="memorial")
    name: Mapped[str] = mapped_column(String(64))               # 称呼，如：妈妈
    relation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    call_me: Mapped[str | None] = mapped_column(String(64), nullable=True)  # TA如何称呼我
    description_mode: Mapped[str] = mapped_column(String(16), default="simple")  # simple/detailed
    simple_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    life_timeline: Mapped[str | None] = mapped_column(Text, nullable=True)
    personality: Mapped[str | None] = mapped_column(Text, nullable=True)  # 性格与口头禅
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    voice_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    owner = relationship("User", back_populates="characters")

class RopeKnot(Base):
    """绳结签到：结绳记事。"""
    __tablename__ = "rope_knots"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    character_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    knot_date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    mood: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_special: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True)
    tier: Mapped[str] = mapped_column(String(16), default="free")  # free/member/premium
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
