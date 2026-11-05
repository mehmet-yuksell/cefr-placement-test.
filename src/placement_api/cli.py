"""``placement-api`` command line: serve the API, run migrations, expire idle sessions."""

from __future__ import annotations

import argparse
import sys

import structlog

from placement.adapters.migrations import upgrade_database
from placement.adapters.sql import make_engine
from placement_api.logs import configure_logging
from placement_api.settings import Settings


def _migrate(settings: Settings) -> int:
    engine = make_engine(settings.database_url)
    try:
        upgrade_database(engine)
    finally:
        engine.dispose()
    structlog.get_logger(__name__).info("migrations_applied", database=engine.dialect.name)
    return 0


def _expire(settings: Settings) -> int:
    from placement_api.container import build_container

    container = build_container(settings)
    try:
        count = container.tests.expire_idle_sessions()
    finally:
        container.close()
    print(count)
    return 0


def _serve(settings: Settings, args: argparse.Namespace) -> int:
    import uvicorn

    if args.migrate:
        _migrate(settings)
    uvicorn.run(
        "placement_api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        workers=1,
        proxy_headers=settings.trust_proxy_headers,
        forwarded_allow_ips="*" if settings.trust_proxy_headers else None,
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=20,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="placement-api")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--migrate", action="store_true", help="apply database migrations first")
    sub.add_parser("migrate", help="apply database migrations and exit")
    sub.add_parser("expire-idle", help="close idle sessions as timeout and print how many")
    args = parser.parse_args(argv)

    settings = Settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    if args.command == "migrate":
        return _migrate(settings)
    if args.command == "expire-idle":
        return _expire(settings)
    return _serve(settings, args)


if __name__ == "__main__":
    sys.exit(main())
