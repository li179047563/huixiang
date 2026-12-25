from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.deps import current_user
from app.db import get_db
from app.kernel.model_gateway import mock_reply
from app.models import RoleInstance, User
from app.models.misc import Letter

router = APIRouter()

class LetterIn(BaseModel):
    character_id: str
    content: str = Field(min_length=1)

@router.post("", status_code=201)
def send_letter(body: LetterIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = db.query(RoleInstance).filter_by(id=body.character_id, owner_id=user.id, is_deleted=False).first()
    if not c: raise HTTPException(404, "角色不存在")
    reply = mock_reply(body.content, c.name, c.call_me)
    letter = Letter(user_id=user.id, character_id=c.id, content=body.content, reply=reply)
    db.add(letter); db.commit(); db.refresh(letter)
    return {"id": letter.id, "character_id": c.id, "content": letter.content,
            "reply": reply, "created_at": letter.created_at.isoformat()}

@router.get("")
def list_letters(character_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = db.query(Letter).filter_by(user_id=user.id)
    if character_id: q = q.filter_by(character_id=character_id)
    return [{"id": l.id, "character_id": l.character_id, "content": l.content,
             "reply": l.reply, "created_at": l.created_at.isoformat()}
            for l in q.order_by(Letter.created_at.desc()).all()]
