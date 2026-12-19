"""Application settings loaded from environment / .env (never committed)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # cwd .env first (backend/.env), repo-root .env as fallback (README setup
    # puts it at the root); real environment variables always win.
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    secret_key: str = "dev-secret-change-me"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    cors_origins: str = "http://localhost:5173"

    database_url: str = "sqlite+aiosqlite:///./paysplit.db"

    hepaid_base_url: str = "https://hepaid-be-dev-14573850302.europe-west1.run.app/v1"
    hepaid_secret_key: str = ""
    hepaid_webhook_secret: str = ""

    dojah_app_id: str = ""
    dojah_secret_key: str = ""
    dojah_base_url: str = "https://sandbox.dojah.io"  # sandbox; override with DOJAH_BASE_URL for live

    smtp_host: str = "smtp.zeptomail.com"
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_name: str = "PaySplit"
    smtp_from_address: str = "no-reply@talentnation.ai"

    # Brevo HTTPS API (port 443) — the production email channel: Render's free
    # tier blocks outbound SMTP ports 25/465/587 since Sept 2025.
    brevo_api_key: str = ""

    # Pay-cycle scheduler (disabled in tests — jobs are idempotent scans
    # anyway, but tests should not fire background work)
    scheduler_enabled: bool = True
    scheduler_jobstore_path: str = "scheduler_jobs.db"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
