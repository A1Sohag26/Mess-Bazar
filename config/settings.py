import os
from datetime import datetime
from zoneinfo import ZoneInfo
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Mess Bazar"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    GEMINI_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""
    OPENAI_API_KEY: str = ""

    # লাইভ সার্ভারে তোলার সময় অবশ্যই .env ফাইলে এগুলো পরিবর্তন করবেন
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "KhulnaMess@2026StrongPassword"
    ADMIN_TOKEN: str = "KhulnaAdmin@2026"
    JWT_SECRET_KEY: str = "super_secret_fallback_key_change_in_env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str = "sqlite+aiosqlite:///./mess_bazar.db"

    TIMEZONE: str = "Asia/Dhaka"
    ORDER_CUTOFF_HOUR: int = 24  # রাত ১২:০০টা পর্যন্ত অর্ডার নেওয়া হবে
    SHRINKAGE_BUFFER_PERCENT: float = 4.0
    MIN_ORDER_AMOUNT_BDT: int = 0  # কোনো ন্যূনতম অর্ডার সীমা নেই

    DELIVERY_ZONES: list[str] = [
        "Nirala",
        "Tutpara",
        "Gollamari",
        "Zero Point & KU Gate",
        "Boyra",
        "Sonadanga",
        "Shib Bari & Moylapota",
        "Rupsha",
        "Khalishpur",
        "Natun Rasta & Boikali",
        "Daulatpur",
        "KUET Gate & Fulbarigate",
    ]
    DELIVERY_DAYS: list[str] = [
        "Saturday",
        "Sunday",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
    ]

    ALLOWED_ORIGINS: list[str] = ["*"]
    RATE_LIMIT_MAX_REQUESTS: int = 8
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def sync_api_keys(self):
        clean_gemini = (self.GEMINI_API_KEY or "").strip().strip('"').strip("'")
        clean_google = (self.GOOGLE_API_KEY or os.getenv("GOOGLE_API_KEY", "")).strip().strip('"').strip("'")
        self.GEMINI_API_KEY = clean_gemini or clean_google
        self.OPENAI_API_KEY = (self.OPENAI_API_KEY or "").strip().strip('"').strip("'")
        return self

    def get_bd_time(self) -> datetime:
        return datetime.now(ZoneInfo(self.TIMEZONE))

    def is_order_open_for_next_morning(self) -> bool:
        current_hour = self.get_bd_time().hour
        if self.ORDER_CUTOFF_HOUR in (0, 24):
            return not (0 <= current_hour < 6)
        return current_hour < self.ORDER_CUTOFF_HOUR


settings = Settings()