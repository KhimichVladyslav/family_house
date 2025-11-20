"""Конфігурація проекту"""
import os
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Налаштування додатку"""
    
    # Telegram Bot
    TELEGRAM_BOT_TOKEN: str
    TELEGRAM_ADMIN_ID: int  # ID головного адміністратора
    TELEGRAM_ADMIN_IDS: Optional[str] = None  # Додаткові адміністратори через кому (наприклад: "123,456,789")
    
    # Database (для Docker використовується ім'я сервісу "postgres")
    DATABASE_URL: str = "postgresql://postgres:postgres@postgres:5432/family_house"
    
    # Redis
    REDIS_URL: str = "redis://redis:6379/0"
    
    # Booking API (приклад для Booking.com або іншого сервісу)
    BOOKING_API_KEY: Optional[str] = None
    BOOKING_API_URL: Optional[str] = None
    
    # ICS календарі для бронювань (найпростіший варіант)
    BOOKING_ICS_URL_1: Optional[str] = None
    BOOKING_ICS_APT_1: Optional[str] = None
    BOOKING_ICS_URL_2: Optional[str] = None
    BOOKING_ICS_APT_2: Optional[str] = None
    BOOKING_ICS_URL_3: Optional[str] = None
    BOOKING_ICS_APT_3: Optional[str] = None
    BOOKING_ICS_URL_4: Optional[str] = None
    BOOKING_ICS_APT_4: Optional[str] = None
    
    # FastAPI
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    
    # Celery
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/0"
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # Ігнорувати додаткові поля з .env які не визначені в класі


settings = Settings()

