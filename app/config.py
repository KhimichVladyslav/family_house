from pydantic import BaseSettings, Field
from functools import lru_cache
class Settings(BaseSettings):
    TELEGRAM_BOT_TOKEN: str = Field(..., env="TELEGRAM_BOT_TOKEN")
    REDIS_URL: str = Field("redis://redis:6379/0", env="REDIS_URL")
    DATABASE_URL: str = Field("sqlite:///data/app.db", env="DATABASE_URL")
    BOT_ALLOWED_CHAT_IDS: str | None = Field(None, env="BOT_ALLOWED_CHAT_IDS")
    TZ: str = Field("Europe/Kyiv", env="TZ")
    ADMIN_USERNAME: str | None = Field(None, env="ADMIN_USERNAME")
    ADMIN_PASSWORD: str | None = Field(None, env="ADMIN_PASSWORD")
    REPORT_CHAT_IDS: str | None = Field(None, env="REPORT_CHAT_IDS")
    DAILY_REPORT_CRON: str | None = Field("0 9 * * *", env="DAILY_REPORT_CRON")
    GOOGLE_SHEETS_ENABLED: bool = Field(False, env="GOOGLE_SHEETS_ENABLED")
    GOOGLE_SHEETS_CREDENTIALS_JSON: str | None = Field(None, env="GOOGLE_SHEETS_CREDENTIALS_JSON")
    GOOGLE_SHEETS_SPREADSHEET: str | None = Field(None, env="GOOGLE_SHEETS_SPREADSHEET")
    BOOKING_ICS_URL_1: str | None = Field(None, env="BOOKING_ICS_URL_1")
    BOOKING_ICS_APT_1: str | None = Field(None, env="BOOKING_ICS_APT_1")
    BOOKING_ICS_URL_2: str | None = Field(None, env="BOOKING_ICS_URL_2")
    BOOKING_ICS_APT_2: str | None = Field(None, env="BOOKING_ICS_APT_2")
    BOOKING_ICS_URL_3: str | None = Field(None, env="BOOKING_ICS_URL_3")
    BOOKING_ICS_APT_3: str | None = Field(None, env="BOOKING_ICS_APT_3")
    BOOKING_ICS_URL_4: str | None = Field(None, env="BOOKING_ICS_URL_4")
    BOOKING_ICS_APT_4: str | None = Field(None, env="BOOKING_ICS_APT_4")
    APT1_INVITE_LINK: str | None = Field(None, env="APT1_INVITE_LINK")
    APT2_INVITE_LINK: str | None = Field(None, env="APT2_INVITE_LINK")
    APT3_INVITE_LINK: str | None = Field(None, env="APT3_INVITE_LINK")
    APT4_INVITE_LINK: str | None = Field(None, env="APT4_INVITE_LINK")
    class Config:
        env_file = ".env"
        case_sensitive = True
@lru_cache()
def get_settings() -> Settings:
    return Settings()
