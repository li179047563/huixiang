from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session
from app.core.security import verify_token
from app.db import get_db
from app.models import User

def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    token = authorization.removeprefix("Bearer ").strip()
    user_id = verify_token(token) if token else None
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return user
