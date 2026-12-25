"""声音相关 Celery 任务：克隆（异步）。

供应商为 mock 时 API 默认同步执行（见 api/voice.py 的 VOICE_CLONE_ASYNC），
接真实供应商后设置 VOICE_CLONE_ASYNC=1 走本任务异步克隆，
前端用 GET /api/voice/clones/{id} 轮询状态。
"""
from app.db import SessionLocal
from app.services.voice_service import execute_clone
from app.tasks.celery_app import celery_app


@celery_app.task(name="voice.clone_voice", bind=True, max_retries=2)
def clone_voice_task(self, clone_asset_id: str) -> dict:
    db = SessionLocal()
    try:
        asset = execute_clone(db, clone_asset_id)
        if asset is None:
            return {"asset_id": clone_asset_id, "status": "not_found"}
        asset.clone_task_id = self.request.id
        db.commit()
        return {"asset_id": asset.id, "status": asset.status}
    finally:
        db.close()
