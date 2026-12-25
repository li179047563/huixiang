from celery import Celery
from app.core.config import settings
celery_app = Celery("huixiang", broker=settings.redis_url, backend=settings.redis_url)
# 异步任务：声音克隆、语音合成、知识库解析、纪念日提醒
