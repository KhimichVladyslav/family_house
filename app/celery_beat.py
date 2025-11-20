"""Celery Beat конфігурація для періодичних задач"""
from app.celery_app import celery
from celery.schedules import crontab

# Налаштування розкладу задач
celery.conf.beat_schedule = {
    # Синхронізація з API букінгу кожні 6 годин
    'sync-booking-data': {
        'task': 'sync_booking_data',
        'schedule': crontab(hour='*/6', minute=0),
    },
    # Щоденний звіт о 9:00 ранку
    'daily-report': {
        'task': 'send_daily_report',
        'schedule': crontab(hour=9, minute=0),
    },
    # Обробка завершених проживань щодня о 00:00
    'process-completed-stays': {
        'task': 'process_completed_stays',
        'schedule': crontab(hour=0, minute=0),
    },
}

# Для запуску beat: celery -A app.celery_app beat

