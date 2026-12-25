from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.deps import current_user
from app.db import get_db
from app.models import RoleInstance, RopeKnot, Subscription, User
from app.models.misc import Letter

router = APIRouter()

@router.get("/export")
def export_my_data(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """导出用户自己的数据（角色信息/绳结/信件/订阅），不含后台记忆与知识库。"""
    chars = db.query(RoleInstance).filter_by(owner_id=user.id, is_deleted=False).all()
    knots = db.query(RopeKnot).filter_by(user_id=user.id).all()
    letters = db.query(Letter).filter_by(user_id=user.id).all()
    sub = db.query(Subscription).filter_by(user_id=user.id).first()
    return {
        "user": {"id": user.id, "nickname": user.nickname},
        "characters": [{"name": c.name, "relation": c.relation, "call_me": c.call_me,
                        "description_mode": c.description_mode,
                        "simple_description": c.simple_description,
                        "life_timeline": c.life_timeline, "personality": c.personality} for c in chars],
        "rope_knots": [{"date": k.knot_date, "mood": k.mood, "note": k.note} for k in knots],
        "letters": [{"content": l.content, "reply": l.reply} for l in letters],
        "subscription": {"tier": sub.tier if sub else "free"},
    }

@router.delete("/characters/{character_id}", status_code=204)
def delete_character_data(character_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(RoleInstance).filter_by(id=character_id, owner_id=user.id).first()
    if c:
        c.is_deleted = True
        db.query(Letter).filter_by(user_id=user.id, character_id=character_id).delete()
        db.commit()

@router.delete("/account", status_code=204)
def delete_account(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """注销：删除用户全部业务数据。生产环境需走冷静期与审计流程。"""
    db.query(Letter).filter_by(user_id=user.id).delete()
    db.query(RopeKnot).filter_by(user_id=user.id).delete()
    db.query(RoleInstance).filter_by(owner_id=user.id).delete()
    db.query(Subscription).filter_by(user_id=user.id).delete()
    db.delete(user); db.commit()
