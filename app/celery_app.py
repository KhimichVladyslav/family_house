from celery import Celery
from config import get_settings
settings=get_settings()
celery=Celery('bookingbot',broker=settings.REDIS_URL,backend=settings.REDIS_URL)
celery.conf.update(timezone=settings.TZ,task_track_started=True,result_expires=3600)
