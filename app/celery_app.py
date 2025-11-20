"""Celery конфігурація"""
from celery import Celery
from app.config import settings

celery = Celery(
    "family_house",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.tasks"]
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 хвилин
    task_soft_time_limit=25 * 60,  # 25 хвилин
)

# Імпортуємо розклад для beat
try:
    import app.celery_beat  # noqa: F401
except ImportError:
    pass

