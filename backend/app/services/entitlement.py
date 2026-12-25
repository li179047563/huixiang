"""会员三级权益与额度服务（供对话 / 声音 / 角色创建等模块调用）。

设计约定：
- 三级：free（免费）/ member（会员）/ premium（高级会员）。
- 到期降级为 free：只冻结权益（不能新建超额角色/音色、额度按 free 计算），
  绝不删除角色、绳结、声音、知识库等任何用户数据。
- 本模块所有函数只 flush、不 commit，事务由调用方控制，
  以便与业务写入（如发送一条对话）保持原子性。
- 额度种类 kind：
    chat            每月对话条数（流量型，按自然月重置）
    voice_seconds   每月语音秒数，ASR/TTS 共用（流量型，按自然月重置）
    characters      角色数上限（存量型，按 role_instances 未删除数计）
    voice_clones    克隆音色数上限（存量型，按 cloning/ready 的 clone 资产计）
    knowledge_bytes 知识库容量字节（存量型，usage_records 全量累计，可负数冲减）

价格与额度数值是 MVP 占位（TODO 产品确认后调整，只改本文件 TIERS）。
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import RoleInstance, Subscription, User
from app.models.billing import UsageRecord, VoiceAsset

# 中国时区（无夏令时，用固定偏移避免依赖 tzdata）
CN_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

TIER_ORDER = {"free": 0, "member": 1, "premium": 2}


@dataclass(frozen=True)
class TierConfig:
    key: str
    name: str
    price_month_cents: int
    price_year_cents: int
    characters: int
    chat_monthly: int
    voice_clones: int
    voice_minutes_monthly: int
    knowledge_bytes: int

    @property
    def voice_seconds_monthly(self) -> int:
        return self.voice_minutes_monthly * 60

    def limit_for(self, kind: str) -> int:
        return {
            "chat": self.chat_monthly,
            "voice_seconds": self.voice_seconds_monthly,
            "characters": self.characters,
            "voice_clones": self.voice_clones,
            "knowledge_bytes": self.knowledge_bytes,
        }[kind]

    def to_dict(self) -> dict:
        return {
            "tier": self.key,
            "name": self.name,
            "price_month_cents": self.price_month_cents,
            "price_year_cents": self.price_year_cents,
            "entitlements": {
                "characters": self.characters,
                "chat_monthly": self.chat_monthly,
                "voice_clones": self.voice_clones,
                "voice_minutes_monthly": self.voice_minutes_monthly,
                "knowledge_bytes": self.knowledge_bytes,
            },
        }


_MB = 1024 * 1024
TIERS: dict[str, TierConfig] = {
    "free": TierConfig(
        key="free", name="免费", price_month_cents=0, price_year_cents=0,
        characters=1, chat_monthly=100, voice_clones=1,
        voice_minutes_monthly=10, knowledge_bytes=10 * _MB,
    ),
    "member": TierConfig(
        key="member", name="会员", price_month_cents=3500, price_year_cents=35000,
        characters=3, chat_monthly=1000, voice_clones=3,
        voice_minutes_monthly=120, knowledge_bytes=200 * _MB,
    ),
    "premium": TierConfig(
        key="premium", name="高级会员", price_month_cents=7900, price_year_cents=79000,
        characters=10, chat_monthly=5000, voice_clones=10,
        voice_minutes_monthly=600, knowledge_bytes=1024 * _MB,
    ),
}

MONTHLY_KINDS = ("chat", "voice_seconds")
STOCK_KINDS = ("characters", "voice_clones", "knowledge_bytes")
UNITS = {
    "chat": "count",
    "voice_seconds": "seconds",
    "characters": "count",
    "voice_clones": "count",
    "knowledge_bytes": "bytes",
}


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def period_key(at: datetime | None = None) -> str:
    return (at or now_cn()).astimezone(CN_TZ).strftime("%Y-%m")


def _aware(dt: datetime | None) -> datetime | None:
    """sqlite 读回的 datetime 可能无 tzinfo，按 UTC 处理。"""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_or_create_subscription(db: Session, user: User) -> Subscription:
    sub = db.query(Subscription).filter_by(user_id=user.id).first()
    if sub is None:
        sub = Subscription(user_id=user.id, tier="free")
        db.add(sub)
        db.flush()
    return sub


def apply_expiry_downgrade(
    db: Session, user: User, at: datetime | None = None
) -> tuple[Subscription, bool]:
    """若付费订阅已到期，降级为 free（保留 expires_at 作为历史，不删任何数据）。

    返回 (subscription, 是否本次发生了降级)。只 flush 不 commit。
    """
    sub = get_or_create_subscription(db, user)
    at = at or datetime.now(timezone.utc)
    expires = _aware(sub.expires_at)
    if sub.tier != "free" and expires is not None and expires <= at:
        sub.tier = "free"
        db.flush()
        return sub, True
    return sub, False


def effective_tier(db: Session, user: User, at: datetime | None = None) -> str:
    """当前有效等级（会自动处理到期降级）。"""
    sub, _ = apply_expiry_downgrade(db, user, at=at)
    return sub.tier if sub.tier in TIERS else "free"


def tier_config(db: Session, user: User) -> TierConfig:
    return TIERS[effective_tier(db, user)]


def current_usage(db: Session, user: User, kind: str, at: datetime | None = None) -> int:
    if kind in MONTHLY_KINDS:
        total = (
            db.query(func.coalesce(func.sum(UsageRecord.amount), 0))
            .filter_by(user_id=user.id, kind=kind, period_key=period_key(at))
            .scalar()
        )
        return int(total or 0)
    if kind == "knowledge_bytes":
        total = (
            db.query(func.coalesce(func.sum(UsageRecord.amount), 0))
            .filter_by(user_id=user.id, kind=kind)
            .scalar()
        )
        return max(int(total or 0), 0)
    if kind == "characters":
        return (
            db.query(func.count(RoleInstance.id))
            .filter_by(owner_id=user.id, is_deleted=False)
            .scalar()
            or 0
        )
    if kind == "voice_clones":
        return (
            db.query(func.count(VoiceAsset.id))
            .filter(
                VoiceAsset.user_id == user.id,
                VoiceAsset.kind == "clone",
                VoiceAsset.status.in_(("cloning", "ready")),
            )
            .scalar()
            or 0
        )
    raise ValueError(f"未知额度种类: {kind}")


@dataclass
class EntitlementCheck:
    allowed: bool
    kind: str
    tier: str
    limit: int
    used: int
    requested: int

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "kind": self.kind,
            "tier": self.tier,
            "limit": self.limit,
            "used": self.used,
            "remaining": self.remaining,
            "requested": self.requested,
        }


class QuotaExceeded(Exception):
    """额度不足。API 层应转成 403，detail 带 check.to_dict()。"""

    def __init__(self, check: EntitlementCheck):
        self.check = check
        super().__init__(
            f"额度不足: {check.kind} 已用 {check.used}/{check.limit}（{check.tier}）"
        )


def check_quota(
    db: Session, user: User, kind: str, amount: int = 1, at: datetime | None = None
) -> EntitlementCheck:
    """额度预检（不扣减）。amount 可为负数（知识库删除冲减时恒允许）。"""
    cfg = tier_config(db, user)
    limit = cfg.limit_for(kind)
    used = current_usage(db, user, kind, at=at)
    return EntitlementCheck(
        allowed=used + amount <= limit,
        kind=kind, tier=cfg.key, limit=limit, used=used, requested=amount,
    )


def consume_quota(
    db: Session,
    user: User,
    kind: str,
    amount: int = 1,
    ref_id: str | None = None,
    at: datetime | None = None,
) -> UsageRecord | None:
    """预检并扣减额度；不足时抛 QuotaExceeded（不写流水）。

    - chat / voice_seconds / knowledge_bytes：写 usage_records 流水并返回。
    - characters / voice_clones：存量型，只做预检（实际占用由业务表计数），返回 None。
    只 flush 不 commit。
    """
    check = check_quota(db, user, kind, amount=amount, at=at)
    if not check.allowed:
        raise QuotaExceeded(check)
    if kind in ("characters", "voice_clones"):
        return None
    record = UsageRecord(
        user_id=user.id,
        kind=kind,
        amount=amount,
        unit=UNITS[kind],
        period_key=period_key(at),
        ref_id=ref_id,
    )
    db.add(record)
    db.flush()
    return record


def usage_summary(db: Session, user: User) -> dict:
    """各额度用量一览（会员页展示用）。"""
    cfg = tier_config(db, user)
    summary = {}
    for kind in MONTHLY_KINDS + STOCK_KINDS:
        used = current_usage(db, user, kind)
        limit = cfg.limit_for(kind)
        summary[kind] = {
            "used": used,
            "limit": limit,
            "remaining": max(limit - used, 0),
            "unit": UNITS[kind],
            # 存量超额（降级后保留的数据）标记为冻结，不删除
            "frozen_excess": max(used - limit, 0) if kind in STOCK_KINDS else 0,
        }
    summary["period_key"] = period_key()
    return summary


def downgrade_expired_subscriptions(db: Session, at: datetime | None = None) -> int:
    """批量到期降级（Celery 定时任务调用）。只改 tier，不删数据。返回降级人数。"""
    at = at or datetime.now(timezone.utc)
    count = 0
    subs = db.query(Subscription).filter(Subscription.tier != "free").all()
    for sub in subs:
        expires = _aware(sub.expires_at)
        if expires is not None and expires <= at:
            sub.tier = "free"
            count += 1
    db.flush()
    return count
