"""Application configuration. Every value can be overridden by an environment variable or .env."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_name: str = "VendorShield AI"
    environment: Literal["development", "test", "production"] = "development"
    enable_api_docs: bool = True

    # Security
    secret_key: str = ""
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_minutes: int = 60
    cookie_secure: bool = False
    allow_registration: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 300

    # Database
    database_url: str = f"sqlite:///{(DATA_DIR / 'vendorshield.db').as_posix()}"

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = str(DATA_DIR / "storage")
    max_upload_mb: int = 10
    max_pdf_pages: int = 300
    s3_bucket: str = ""
    s3_prefix: str = "vendorshield"
    s3_kms_key_id: str = ""

    # AI
    ai_provider: Literal["mock", "bedrock"] = "mock"
    aws_region: str = "us-east-1"
    bedrock_model_id: str = ""
    bedrock_max_tokens: int = 8000
    bedrock_connect_timeout: int = 10
    bedrock_read_timeout: int = 120
    bedrock_max_attempts: int = 3
    ai_max_input_chars: int = 120_000

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if "*" in self.cors_origin_list:
            raise ValueError("CORS_ORIGINS must list exact origins; '*' is not allowed with cookie sessions")
        if self.is_production:
            if len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be at least 32 characters in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        elif not self.secret_key:
            self.secret_key = _development_secret()
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        if self.ai_provider == "bedrock" and not self.bedrock_model_id:
            raise ValueError("BEDROCK_MODEL_ID is required when AI_PROVIDER=bedrock")
        return self


def _development_secret() -> str:
    """Create one random secret per machine so nobody develops with a published key."""
    path = DATA_DIR / ".dev_secret_key"
    if path.exists() and len(value := path.read_text().strip()) >= 32:
        return value
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(48)
    path.write_text(value)
    return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
