"""绳结签到 API（挂载前缀 /api/rope）。

结绳记事，断签不惩罚：累计结数永不清零，连续天数仅作展示。
"""
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import current_user
from app.db import get_db
from app.models import RoleInstance, RopeKnot, User
from app.services import rope_service

router = APIRouter()


class TieIn(BaseModel):
    character_id: str | None = None
    mood: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=2000)
    is_special: bool = False  # 特殊日大结（如生日、忌日、纪念日）


class BackfillIn(TieIn):
    knot_date: date  # 补结日期，必须是过去（或今天）


class KnotPatchIn(BaseModel):
    mood: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=2000)
    is_special: bool | None = None


def _out(k: RopeKnot) -> dict:
    return {
        "id": k.id,
        "character_id": k.character_id,
        "knot_date": k.knot_date,
        "mood": k.mood,
        "note": k.note,
        "is_special": k.is_special,
        "created_at": k.created_at.isoformat() if k.created_at else None,
    }


def _check_character(db: Session, user: User, character_id: str | None) -> None:
    if character_id is None:
        return
    exists = (
        db.query(RoleInstance)
        .filter_by(id=character_id, owner_id=user.id, is_deleted=False)
        .first()
    )
    if not exists:
        raise HTTPException(404, "角色不存在")


def _tie(db: Session, user: User, knot_date: date, body: TieIn, response: Response) -> dict:
    _check_character(db, user, body.character_id)
    knot, created, milestone = rope_service.tie_knot(
        db, user, knot_date,
        character_id=body.character_id, mood=body.mood,
        note=body.note, is_special=body.is_special,
    )
    db.commit()
    db.refresh(knot)
    response.status_code = 201 if created else 200  # 幂等重复系结返回 200 + 已有结
    return {
        "knot": _out(knot),
        "created": created,
        "milestone": milestone,  # 7/30/100 结时含回响文案，否则 null
        "stats": rope_service.knot_stats(db, user, body.character_id),
    }


@router.post("")
def tie_today(
    body: TieIn, response: Response,
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    """系结（今天，Asia/Shanghai）。同日重复调用幂等。"""
    return _tie(db, user, rope_service.today_cn(), body, response)


@router.post("/backfill")
def backfill(
    body: BackfillIn, response: Response,
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    """补结：为过去的日期补一个结。未来日期 422；同日重复补结幂等。"""
    if body.knot_date > rope_service.today_cn():
        raise HTTPException(422, "不能为未来的日期系结")
    return _tie(db, user, body.knot_date, body, response)


@router.get("")
def list_knots(
    month: str | None = Query(default=None, description="按月筛选 YYYY-MM，不传为全部"),
    character_id: str | None = None,
    special_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    q = db.query(RopeKnot).filter(RopeKnot.user_id == user.id)
    if month is not None:
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
            raise HTTPException(422, "month 格式应为 YYYY-MM")
        q = q.filter(RopeKnot.knot_date.like(f"{month}-%"))
    if character_id is not None:
        q = q.filter(RopeKnot.character_id == character_id)
    if special_only:
        q = q.filter(RopeKnot.is_special.is_(True))
    total = q.count()
    rows = (
        q.order_by(RopeKnot.knot_date.desc(), RopeKnot.created_at.desc())
        .offset(offset).limit(limit).all()
    )
    return {"items": [_out(k) for k in rows], "total": total}


@router.get("/stats")
def stats(
    character_id: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    """累计结数/当前连续/最长连续/大结数/里程碑进度。断签不清零累计。"""
    return rope_service.knot_stats(db, user, character_id)


@router.patch("/{knot_id}")
def patch_knot(
    knot_id: str, body: KnotPatchIn,
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    """编辑心情/备注/大结标记。"""
    knot = db.query(RopeKnot).filter_by(id=knot_id, user_id=user.id).first()
    if not knot:
        raise HTTPException(404, "绳结不存在")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(knot, field, value)
    db.commit()
    db.refresh(knot)
    return _out(knot)
