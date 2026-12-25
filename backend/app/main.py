from fastapi import FastAPI
from app.api import admin, auth, characters, chat, letters, membership, privacy, rope, voice
from app.core.config import settings

from app.db import Base, engine
import app.models  # noqa: F401  注册模型
Base.metadata.create_all(bind=engine)  # MVP 起步；生产改用 Alembic 迁移

app = FastAPI(title="回响 Huixiang API", version="0.1.0")
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(characters.router, prefix="/api/characters", tags=["characters"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(rope.router, prefix="/api/rope", tags=["绳结"])
app.include_router(membership.router, prefix="/api/membership", tags=["membership"])
app.include_router(voice.router, prefix="/api/voice", tags=["voice"])
app.include_router(letters.router, prefix="/api/letters", tags=["letters"])
app.include_router(privacy.router, prefix="/api/privacy", tags=["privacy"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])

@app.get("/health")
def health():
    return {"status": "ok", "env": settings.app_env,
            "realtime_voice": settings.feature_realtime_voice,
            "realtime_video": settings.feature_realtime_video}
