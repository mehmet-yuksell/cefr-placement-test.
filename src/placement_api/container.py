"""Composition root: builds the adapters and services from :class:`Settings`."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import version as package_version

from sqlalchemy import Engine

from placement.adapters.google_identity import GoogleIdTokenVerifier
from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import SqlSessionRepository, make_engine
from placement.adapters.tokens import JwtTokenCodec
from placement.bank import load_bank
from placement.repositories import AbstractItemRepository, BankItemRepository
from placement.security import derive_key, load_or_create_key, parse_key
from placement.services import (
    AdminService,
    Clock,
    SeedPolicy,
    ShareService,
    SystemClock,
    TestService,
    TestSettings,
)
from placement.services.share_service import bank_fingerprint
from placement_api.metrics import PrometheusTelemetry
from placement_api.ratelimit import RateLimiter, build_limiter
from placement_api.settings import Settings


class ConfigurationError(RuntimeError):
    """The settings cannot work together (raised at startup, before serving any request)."""


@dataclass
class Container:
    settings: Settings
    engine: Engine
    sessions: SqlSessionRepository
    items: AbstractItemRepository
    tests: TestService
    admin: AdminService
    shares: ShareService
    telemetry: PrometheusTelemetry
    limiter: RateLimiter
    google: GoogleIdTokenVerifier | None = None

    def close(self) -> None:
        self.engine.dispose()


def master_key(settings: Settings) -> bytes:
    if settings.secret_key is not None:
        return parse_key(settings.secret_key.get_secret_value())
    return load_or_create_key(settings.key_file)


def build_container(
    settings: Settings, *, items: AbstractItemRepository | None = None, clock: Clock | None = None
) -> Container:
    engine = make_engine(settings.database_url, pool_size=settings.database_pool_size)
    if settings.auto_migrate:
        upgrade_database(engine)
    sessions = SqlSessionRepository(engine)
    items = items or BankItemRepository(load_bank(settings.item_bank_dir, settings.audio_dir))
    if settings.listening_enabled and not items.has_listening():
        raise ConfigurationError(
            "PLACEMENT_LISTENING_ENABLED is set but the item bank has no listening items; "
            "add listening items (with clips in PLACEMENT_AUDIO_DIR) or turn listening off"
        )
    key = master_key(settings)
    tokens = JwtTokenCodec(derive_key(key, "tokens"))
    telemetry = PrometheusTelemetry()
    tests = TestService(
        sessions,
        items,
        tokens,
        hash_key=key,
        clock=clock or SystemClock(),
        seeds=SeedPolicy(base=settings.seed),
        telemetry=telemetry,
        settings=TestSettings(
            session_idle_ttl=settings.session_idle_ttl,
            token_ttl=settings.token_ttl,
            allow_fixed_mode=settings.allow_fixed_mode,
            default_mode=settings.test_mode,
            rapid_guess_mode=settings.rapid_guess_mode,
            listening_enabled=settings.listening_enabled,
            audio_dir=settings.audio_dir,
        ),
    )
    shares = ShareService(
        sessions,
        tests,
        signing_key=derive_key(key, "shares"),
        clock=clock or SystemClock(),
        test_version=f"{package_version('placement')}+bank.{bank_fingerprint(items.bank)}",
    )
    admin = AdminService(
        sessions,
        items,
        tokens,
        password=settings.admin_password.get_secret_value() if settings.admin_password else None,
        token_ttl_s=settings.admin_token_ttl_minutes * 60,
    )
    return Container(
        settings,
        engine,
        sessions,
        items,
        tests,
        admin,
        shares,
        telemetry,
        build_limiter(
            limit=settings.rate_limit_per_minute,
            redis_url=settings.redis_url.get_secret_value() if settings.redis_url else None,
        ),
        GoogleIdTokenVerifier(settings.google_client_id) if settings.google_client_id else None,
    )
