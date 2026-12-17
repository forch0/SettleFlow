"""Application settings loaded from environment variables.

All settings use the ``SETTLEFLOW_`` environment prefix. See ``.env.example``
for the full list.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETTLEFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SettleFlow"
    environment: str = "development"
    debug: bool = False

    database_url: str = (
        "postgresql+psycopg://settleflow:settleflow@localhost:5433/settleflow"
    )
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    jwt_secret: str = "dev-insecure-change-me-32-byte-minimum"
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 7 * 24 * 60 * 60
    refresh_cookie_name: str = "sf_refresh"
    refresh_cookie_secure: bool = False

    # How enqueued jobs reach a worker:
    #   celery   — publish to the broker (production)
    #   inline   — run synchronously on a fresh session (local dev, no Redis)
    #   disabled — leave jobs pending; callers drive processing explicitly
    #              (tests, manual replay tooling)
    dispatch_mode: Literal["celery", "inline", "disabled"] = "celery"

    # Uploads / import limits
    storage_dir: Path = Path("./storage")
    max_upload_bytes: int = 50 * 1024 * 1024
    max_import_rows: int = 500_000

    # Reconciliation defaults
    settlement_grace_days: int = 5
    max_group_size: int = 10
    max_group_candidates: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()
