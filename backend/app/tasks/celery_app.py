import os

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "huixiang",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.voice_tasks", "app.tasks.membership_tasks"],
)
# 异步任务：声音克隆、语音合成、知识库解析、纪念日提醒、会员到期降级
celery_app.conf.update(
    # 本地/测试可设 CELERY_TASK_ALWAYS_EAGER=1 同步执行（无需 Redis）
    task_always_eager=os.getenv("CELERY_TASK_ALWAYS_EAGER", "") == "1",
    task_eager_propagates=False,
    broker_connection_retry_on_startup=False,
    timezone="Asia/Shanghai",
    beat_schedule={
        # 每日凌晨扫描到期订阅并降级（只冻结权益、不删数据）
        "expire-subscriptions-daily": {
            "task": "membership.expire_subscriptions",
            "schedule": crontab(hour=3, minute=0),
        },
    },
)
