from celery.schedules import crontab
from .celery_app import celery
from .config import get_settings
settings=get_settings()
def parse_cron(expr: str):
    parts=(expr or "0 9 * * *").split(); parts+=["*"]*(5-len(parts)); minute,hour,dom,mon,dow=parts[:5]; return dict(minute=minute,hour=hour,day_of_month=dom,month_of_year=mon,day_of_week=dow)
celery.conf.beat_schedule={ "booking-ics-sync":{"task":"app.tasks.sync_booking_ics","schedule":crontab(minute="*/5")} }
