from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://fitme:fitme@postgres:5432/fitme"
    redis_url: str = "redis://redis:6379/0"

    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_timeout_seconds: float = 90.0

    # Virtual try-on: OpenAI image edits if its key is set, else Google Gemini.
    # No key at all = the feature is hidden.
    openai_api_key: SecretStr = SecretStr("")
    openai_image_model: str = "gpt-image-2"
    openai_image_quality: Literal["low", "medium", "high", "auto"] = "medium"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_timeout_seconds: float = 120.0

    # Product import (POST /api/v1/products/import). Browser and OCR are optional
    # extras: they need `playwright` / `paddleocr` installed and are off by default.
    import_timeout_seconds: float = 12.0
    import_cache_ttl_seconds: int = 24 * 3600  # size charts rarely change
    import_negative_cache_ttl_seconds: int = 1800
    import_limit_per_hour: int = 30  # per client IP
    import_host_limit_per_minute: int = 20  # per shop, all clients together
    import_browser_enabled: bool = False
    import_ocr_enabled: bool = False
    # Run the browser and OCR in the separate import worker (SERVICE_ROLE=import-worker,
    # arq queue "arq:import") instead of in this process: they need 1-2 GB of RAM.
    import_worker_enabled: bool = False
    # Paid readers for shops that refuse our own request (product_import/fallback.py).
    # No key = off. The limit counts paid requests of all visitors together.
    firecrawl_api_key: SecretStr = SecretStr("")
    apify_api_token: SecretStr = SecretStr("")
    import_paid_limit_per_day: int = 200

    jwt_secret: SecretStr = SecretStr("dev-only-change-me")
    jwt_ttl_hours: int = 12
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")
    cookie_secure: bool = False

    frontend_url: str = "http://localhost:3000"
    trust_proxy: bool = True

    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: str = "/data/uploads"
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_access_key: SecretStr = SecretStr("")
    s3_secret_key: SecretStr = SecretStr("")

    max_upload_mb: int = 10
    image_max_side: int = 1568

    # USD per 1M tokens — used only for the cost estimate in the admin summary.
    price_input_per_mtok: float = 3.0
    price_output_per_mtok: float = 15.0

    sentry_dsn: str = ""
    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg(cls, v: str) -> str:
        # Hosting platforms (Railway, Heroku) hand out plain postgres:// URLs.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix) :]
        return v

    @property
    def try_on_provider(self) -> Literal["openai", "gemini"] | None:
        if self.openai_api_key.get_secret_value():
            return "openai"
        if self.gemini_api_key.get_secret_value():
            return "gemini"
        return None

    @property
    def try_on_model(self) -> str:
        if self.try_on_provider == "openai":
            return self.openai_image_model
        return self.gemini_image_model

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_url.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
