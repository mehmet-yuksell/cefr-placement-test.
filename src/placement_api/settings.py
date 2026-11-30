"""Runtime configuration, read from ``PLACEMENT_*`` environment variables (and an optional ``.env``)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PLACEMENT_", env_file=".env", extra="ignore", frozen=True, populate_by_name=True
    )

    environment: Literal["development", "test", "production"] = "development"

    # Storage. SQLite is fine for one node; use PostgreSQL for more than one replica.
    # DATABASE_URL is what hosted Postgres integrations (Neon on Vercel) inject; postgres:// URLs are normalised.
    database_url: str = Field(
        default=f"sqlite:///{(DATA_DIR / 'placement.db').as_posix()}",
        validation_alias=AliasChoices("PLACEMENT_DATABASE_URL", "DATABASE_URL"),
    )
    database_pool_size: int = Field(default=5, ge=1, le=100)
    auto_migrate: bool = False
    # The validated item bank (JSON files). Containers set this explicitly.
    item_bank_dir: Path = DATA_DIR / "item_bank"
    # Listening clips (audio_path values in the bank are relative to this directory).
    audio_dir: Path = DATA_DIR / "audio"

    # Secrets. Multi-instance deployments must set PLACEMENT_SECRET_KEY (64+ hex characters) on every replica;
    # otherwise a key file is created on first use (single node only).
    secret_key: SecretStr | None = None
    key_file: Path = Field(
        default=DATA_DIR / "secret.key", validation_alias=AliasChoices("PLACEMENT_KEY_FILE", "PLACEMENT_KEY")
    )
    admin_password: SecretStr | None = None

    # Test behaviour.
    seed: int | None = None
    allow_fixed_mode: bool = Field(
        default=False, validation_alias=AliasChoices("PLACEMENT_ALLOW_FIXED_MODE", "PLACEMENT_ALLOW_FIXED")
    )
    # Test form for new sessions: "linear" (every question open from the start, default) or "adaptive" (multistage;
    # a part opens when the previous one is answered). Running sessions keep the form they started with.
    test_mode: Literal["linear", "adaptive"] = "linear"
    # Rapid-guess handling: off (plain scores), flag (warn only) or exclude (drop rapid answers from the score).
    rapid_guess_mode: Literal["off", "flag", "exclude"] = "off"
    # Listening module: off by default; when on, the bank must contain listening items.
    listening_enabled: bool = False
    session_idle_ttl_minutes: int = Field(default=120, ge=5)
    token_ttl_hours: int = Field(default=24, ge=1, le=168)
    admin_token_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    expiry_sweep_seconds: int = Field(default=300, ge=0)

    # HTTP.
    cors_origins: list[str] = Field(default_factory=list)
    # Number of trusted reverse proxies in front of the API (each appends one X-Forwarded-For entry).
    # 0 ignores the header; 1 means "the address the nearest proxy saw", and so on.
    proxy_hops: int = Field(default=0, ge=0, le=5)
    rate_limit_per_minute: int = Field(default=30, ge=0)
    # Shared rate-limit windows for all replicas (redis://host:6379/0). Unset: per-process memory.
    redis_url: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("PLACEMENT_REDIS_URL", "REDIS_URL", "KV_URL")
    )
    metrics_enabled: bool = True
    # Optional Google sign-in: the OAuth 2.0 web client id (…apps.googleusercontent.com). Unset: no Google button.
    google_client_id: str | None = Field(
        default=None, validation_alias=AliasChoices("PLACEMENT_GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_ID")
    )

    # Logging.
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    @field_validator("admin_password", "secret_key", "redis_url")
    @classmethod
    def _empty_is_unset(cls, value: SecretStr | None) -> SecretStr | None:
        return value if value is not None and value.get_secret_value() else None

    @field_validator("database_url")
    @classmethod
    def _sqlalchemy_url(cls, value: str) -> str:
        # Hosting providers hand out libpq URLs; SQLAlchemy needs the driver named (psycopg 3).
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("google_client_id")
    @classmethod
    def _google_client_id(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not value.endswith(".apps.googleusercontent.com"):
            raise ValueError("GOOGLE_CLIENT_ID must be an OAuth web client id ending in .apps.googleusercontent.com")
        return value

    @model_validator(mode="after")
    def _production_needs_explicit_secrets(self) -> Settings:
        # A key file is per host: replicas would hash identities differently and reject each other's tokens.
        if self.environment == "production" and self.secret_key is None:
            raise ValueError("PLACEMENT_SECRET_KEY must be set in production")
        return self

    @property
    def session_idle_ttl(self) -> timedelta:
        return timedelta(minutes=self.session_idle_ttl_minutes)

    @property
    def token_ttl(self) -> timedelta:
        return timedelta(hours=self.token_ttl_hours)
