from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.deps import current_user
from app.db import get_db
from app.models import RoleInstance, User
from app.schemas import CharacterIn, CharacterOut
from app.services.entitlement import QuotaExceeded, check_quota

router = APIRouter()

def _out(c: RoleInstance) -> CharacterOut:
    days = (datetime.now(timezone.utc) - c.created_at.replace(tzinfo=timezone.utc)).days if c.created_at else 0
    return CharacterOut(**{k: getattr(c, k) for k in CharacterIn.model_fields},
                        id=c.id, role_type_key=c.role_type_key, accompanied_days=max(days, 0))

def _validate(body: CharacterIn):
    if body.description_mode not in ("simple", "detailed"):
        raise HTTPException(422, "description_mode 只能是 simple 或 detailed")
    if body.description_mode == "simple" and not (body.simple_description or "").strip():
        raise HTTPException(422, "简易描述不能为空")

@router.post("", response_model=CharacterOut, status_code=201)
def create_character(body: CharacterIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _validate(body)
    try:
        check_quota(db, user, "characters", 1)
    except QuotaExceeded as e:
        raise HTTPException(403, "当前等级角色数量已达上限，升级会员可创建更多")
    c = RoleInstance(owner_id=user.id, **body.model_dump())
    db.add(c); db.commit(); db.refresh(c)
    return _out(c)

@router.get("", response_model=list[CharacterOut])
def list_characters(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.query(RoleInstance).filter_by(owner_id=user.id, is_deleted=False).all()
    return [_out(c) for c in rows]

@router.get("/{character_id}", response_model=CharacterOut)
def get_character(character_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(RoleInstance).filter_by(id=character_id, owner_id=user.id, is_deleted=False).first()
    if not c: raise HTTPException(404, "角色不存在")
    return _out(c)

@router.put("/{character_id}", response_model=CharacterOut)
def update_character(character_id: str, body: CharacterIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _validate(body)
    c = db.query(RoleInstance).filter_by(id=character_id, owner_id=user.id, is_deleted=False).first()
    if not c: raise HTTPException(404, "角色不存在")
    for k, v in body.model_dump().items(): setattr(c, k, v)
    db.commit(); db.refresh(c)
    return _out(c)

@router.delete("/{character_id}", status_code=204)
def delete_character(character_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(RoleInstance).filter_by(id=character_id, owner_id=user.id, is_deleted=False).first()
    if not c: raise HTTPException(404, "角色不存在")
    c.is_deleted = True; db.commit()
