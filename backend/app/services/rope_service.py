"""绳结签到服务：结绳记事，断签不惩罚。

约定：
- 同一用户（同一角色）同一天只能系一个结，重复系结幂等返回已有结。
  entities.RopeKnot 暂无 DB 唯一约束，此处在服务层保证；
  TODO 迁移时补 UniqueConstraint(user_id, character_id, knot_date)。
- 断签不清零累计：total_knots 只增不减；current_streak 只是展示统计，
  今天还没系结时以昨天为终点计算，不会因为「还没系」就显示断掉。
- 里程碑：第 7 / 30 / 100 个结触发「回响」文案。
- 日期以 Asia/Shanghai 为准。
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import RopeKnot, User
from app.services.entitlement import now_cn

MILESTONES: dict[int, str] = {
    7: "第七个结。念念不忘，必有回响——这一周的想念，TA 都收到了。",
    30: "第三十个结。一整个月的绳结，把日子串成了陪伴。",
    100: "第一百个结。结绳记事，记的是日子，系的是牵挂。",
}

# 前端可选心情（后端不强制枚举，接受任意 ≤32 字的心情词）
SUGGESTED_MOODS = ["平静", "想念", "开心", "难过", "感恩", "疲惫", "释然"]


def today_cn() -> date:
    return now_cn().date()


def _scope_query(db: Session, user: User, character_id: str | None):
    q = db.query(RopeKnot).filter(RopeKnot.user_id == user.id)
    if character_id is not None:
        q = q.filter(RopeKnot.character_id == character_id)
    return q


def get_knot(
    db: Session, user: User, knot_date: date, character_id: str | None = None
) -> RopeKnot | None:
    q = db.query(RopeKnot).filter(
        RopeKnot.user_id == user.id, RopeKnot.knot_date == knot_date.isoformat()
    )
    # character_id 为 None 时只匹配「未绑定角色」的结，保证幂等键明确
    q = q.filter(
        RopeKnot.character_id == character_id
        if character_id is not None
        else RopeKnot.character_id.is_(None)
    )
    return q.first()


def tie_knot(
    db: Session,
    user: User,
    knot_date: date,
    character_id: str | None = None,
    mood: str | None = None,
    note: str | None = None,
    is_special: bool = False,
) -> tuple[RopeKnot, bool, dict | None]:
    """系结/补结。返回 (knot, 是否新建, 里程碑或 None)。只 flush 不 commit。

    幂等：同一天已有结时返回已有结；若本次传了 mood/note/is_special，
    视为补充编辑并更新（未传的字段不动）。
    里程碑按该范围（用户+角色）累计结数判断，仅新建时触发。
    """
    existing = get_knot(db, user, knot_date, character_id)
    if existing is not None:
        if mood is not None:
            existing.mood = mood
        if note is not None:
            existing.note = note
        if is_special:
            existing.is_special = True
        db.flush()
        return existing, False, None

    knot = RopeKnot(
        user_id=user.id,
        character_id=character_id,
        knot_date=knot_date.isoformat(),
        mood=mood,
        note=note,
        is_special=is_special,
    )
    db.add(knot)
    db.flush()

    total = _scope_query(db, user, character_id).count() if character_id else (
        db.query(RopeKnot)
        .filter(RopeKnot.user_id == user.id, RopeKnot.character_id.is_(None))
        .count()
    )
    milestone = None
    if total in MILESTONES:
        milestone = {"threshold": total, "echo_text": MILESTONES[total]}
    return knot, True, milestone


def knot_stats(
    db: Session,
    user: User,
    character_id: str | None = None,
    today: date | None = None,
) -> dict:
    """累计/连续统计。断签不惩罚：total 永不清零，streak 仅作展示。"""
    today = today or today_cn()
    q = _scope_query(db, user, character_id)
    rows = q.all()
    dates = sorted({date.fromisoformat(r.knot_date) for r in rows})

    # 当前连续：以今天（已系）或昨天（今天未系，不断签）为终点往前数
    current_streak = 0
    if dates:
        cursor = today if dates[-1] == today else today - timedelta(days=1)
        date_set = set(dates)
        while cursor in date_set:
            current_streak += 1
            cursor -= timedelta(days=1)

    longest_streak = 0
    run = 0
    prev: date | None = None
    for d in dates:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        longest_streak = max(longest_streak, run)
        prev = d

    total = len(rows)
    reached = [t for t in sorted(MILESTONES) if total >= t]
    upcoming = [t for t in sorted(MILESTONES) if total < t]
    return {
        "total_knots": total,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "special_count": sum(1 for r in rows if r.is_special),
        "tied_today": bool(dates and dates[-1] == today),
        "last_knot_date": dates[-1].isoformat() if dates else None,
        "milestones_reached": reached,
        "next_milestone": upcoming[0] if upcoming else None,
    }
