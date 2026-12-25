"""会员相关 Celery 任务：到期降级扫描（每日，见 celery_app beat_schedule）。

降级只把 tier 置为 free 冻结权益，绝不删除角色/绳结/声音/知识库数据。
即时查询路径（GET /api/membership/me、额度预检）也会做同样的惰性降级，
本任务只是兜底批量处理。
"""
from app.db import SessionLocal
from app.services.entitlement import downgrade_expired_subscriptions
from app.tasks.celery_app import celery_app


@celery_app.task(name="membership.expire_subscriptions")
def expire_subscriptions_task() -> dict:
    db = SessionLocal()
    try:
        count = downgrade_expired_subscriptions(db)
        db.commit()
        return {"downgraded": count}
    finally:
        db.close()
