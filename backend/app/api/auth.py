import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import create_token
from app.db import get_db
from app.models import Subscription, User
from app.schemas import WechatLoginIn

router = APIRouter()

async def _openid_from_code(code: str) -> str:
    if not settings.wechat_appid:
        return f"dev-{code}"  # 本地开发模式：未配置小程序 AppID 时用 code 派生
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get("https://api.weixin.qq.com/sns/jscode2session", params={
            "appid": settings.wechat_appid, "secret": settings.wechat_secret,
            "js_code": code, "grant_type": "authorization_code"})
    data = r.json()
    if "openid" not in data:
        raise HTTPException(status_code=400, detail=f"微信登录失败: {data.get('errmsg', 'unknown')}")
    return data["openid"]

@router.post("/wechat-login")
async def wechat_login(body: WechatLoginIn, db: Session = Depends(get_db)):
    openid = await _openid_from_code(body.code)
    user = db.query(User).filter(User.openid == openid).first()
    if not user:
        user = User(openid=openid, nickname=body.nickname, avatar_url=body.avatar_url)
        db.add(user); db.flush()
        db.add(Subscription(user_id=user.id, tier="free"))
        db.commit(); db.refresh(user)
    return {"token": create_token(user.id),
            "user": {"id": user.id, "nickname": user.nickname, "avatar_url": user.avatar_url}}
