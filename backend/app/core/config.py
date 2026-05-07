"""Application settings — read from environment variables / .env."""
from functools import lru_cache

from pydantic import EmailStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_env: str = "dev"
    app_name: str = "Satisfaction"
    app_base_url: str = "http://localhost:8000"
    frontend_base_url: str = "http://localhost:5173"
    log_level: str = "INFO"

    # --- Security ---
    secret_key: str = Field(
        default="dev-only-secret-change-me-in-production-min-48-chars",
        min_length=32,
    )
    jwt_algorithm: str = "HS256"
    access_token_ttl_min: int = 30
    refresh_token_ttl_days: int = 14

    # --- Bootstrap ---
    bootstrap_admin_email: EmailStr = "admin@example.com"
    bootstrap_admin_password: str = "change-me-too"
    bootstrap_admin_full_name: str = "Super Admin"

    # --- Database ---
    database_url: str = (
        "postgresql+asyncpg://satisfaction:satisfaction@localhost:5432/satisfaction"
    )

    # --- Email ---
    resend_api_key: str = ""
    resend_from_name: str = "MEDIANET — Satisfaction"
    resend_from_email: EmailStr = "satisfaction@example.com"

    # --- Scheduler ---
    scheduler_enabled: bool = True
    scheduler_tick_seconds: int = 60
    # 'manual' (default) → cycles are created in DRAFT status, must be approved by a human.
    # 'auto'             → cycles are created and immediately sent without approval.
    scheduler_mode: str = "manual"

    # --- Google Sheets polling (response collection method 3) ---
    google_service_account_json: str = ""  # path or raw JSON; empty = polling disabled
    sheet_poll_interval_minutes: int = 15

    # --- Survey defaults ---
    default_response_window_days: int = 14
    default_reminder_after_days: int = 7
    default_language: str = "fr"

    @property
    def email_enabled(self) -> bool:
        return bool(self.resend_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
