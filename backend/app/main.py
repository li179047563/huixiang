import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.api import admin, auth, characters, chat, letters, membership, privacy, rope, voice
from app.core.config import settings

from app.db import Base, SessionLocal, engine
import app.models  # noqa: F401  注册模型
Base.metadata.create_all(bind=engine)  # MVP 起步；生产改用 Alembic 迁移

logger = logging.getLogger("huixiang.main")
# 让 huixiang.* 日志（尤其启动 seed 的成败）在 uvicorn 下也可见，
# 不动 root/uvicorn 的日志配置。
_hx_logger = logging.getLogger("huixiang")
if not _hx_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"))
    _hx_logger.addHandler(_handler)
    _hx_logger.setLevel(logging.INFO)
    _hx_logger.propagate = False


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """启动自动建表（上方 create_all）+ 幂等 seed。

    seed 失败只打日志、不阻断启动：对话链路有惰性种子兜底
    （chat._ensure_seeds），也可手动 `python -m app.seed` 补跑。
    """
    try:
        from app.seed import seed_all

        db = SessionLocal()
        try:
            seed_all(db)
        finally:
            db.close()
    except Exception:  # noqa: BLE001 - seed 失败不阻断服务启动
        logger.exception("启动 seed 失败（不阻断启动，可手动 python -m app.seed 补跑）")
    yield


app = FastAPI(title="回响 Huixiang API", version="0.1.0", lifespan=lifespan)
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
