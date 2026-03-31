"""
settings.py  –  Upstream API configuration
"""
from __future__ import annotations
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── App ────────────────────────────────────────────────────────────
    app_name: str = "fintech-upstream-api"
    app_version: str = "1.0.0"
    app_env: str = Field("dev", env="APP_ENV")
    debug: bool = Field(False, env="DEBUG")
    log_level: str = Field("INFO", env="LOG_LEVEL")

    # ── Server ──────────────────────────────────────────────────────────
    host: str = Field("0.0.0.0", env="HOST")
    port: int = Field(8000, env="PORT")
    allowed_origins: List[str] = Field(["*"], env="ALLOWED_ORIGINS")

    # ── Auth ────────────────────────────────────────────────────────────
    api_key_header: str = "X-API-Key"
    api_keys: List[str] = Field(["dev-key-replace-me"], env="API_KEYS")
    jwt_secret: str = Field("dev-jwt-secret-replace-me", env="JWT_SECRET")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(60, env="JWT_EXPIRE_MINUTES")

    # ── Lakehouse / Athena ──────────────────────────────────────────────
    aws_region: str = Field("us-east-1", env="AWS_REGION")
    athena_s3_staging_dir: str = Field(
        "s3://fintech-athena-results/staging/", env="ATHENA_S3_STAGING_DIR"
    )
    athena_database: str = Field("fintech", env="ATHENA_DATABASE")
    glue_catalog: str = Field("AwsDataCatalog", env="GLUE_CATALOG")

    # ── Metadata / Operational DB (Postgres) ───────────────────────────
    db_url: str = Field(
        "postgresql+asyncpg://fintech:fintech@localhost:5432/upstream_meta",
        env="DATABASE_URL",
    )

    # ── Redis cache ─────────────────────────────────────────────────────
    redis_url: str = Field("redis://localhost:6379/0", env="REDIS_URL")
    cache_ttl_seconds: int = Field(300, env="CACHE_TTL_SECONDS")

    # ── Pagination ──────────────────────────────────────────────────────
    default_page_size: int = 50
    max_page_size: int = 1000

    # ── Rate limiting ───────────────────────────────────────────────────
    rate_limit_per_minute: int = Field(600, env="RATE_LIMIT_PER_MINUTE")

    class Config:
        env_file = ".env"
        case_sensitive = False


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
