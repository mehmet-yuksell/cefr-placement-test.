"""Rate limiters: in-memory and Redis sliding windows, fallback, and the API under a Redis outage."""

from __future__ import annotations

import fakeredis
import pytest
import structlog
from fastapi.testclient import TestClient
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from placement.errors import RateLimitedError
from placement_api.app import create_app
from placement_api.container import build_container
from placement_api.ratelimit import (
    REDIS_RETRY_AFTER_S,
    RedisSlidingWindowLimiter,
    SlidingWindowLimiter,
    build_limiter,
)
from placement_api.settings import Settings
from tests.support import FakeClock, device_id


class Ticker:
    """A controllable time source (seconds)."""

    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


def redis_limiter(limit: int, ticker: Ticker, client: Redis | None = None) -> RedisSlidingWindowLimiter:
    return RedisSlidingWindowLimiter(
        client or fakeredis.FakeRedis(),
        limit=limit,
        window_s=60,
        clock_ms=lambda: int(ticker.now * 1000),
        monotonic=ticker,
    )


def memory_limiter(limit: int, ticker: Ticker) -> SlidingWindowLimiter:
    return SlidingWindowLimiter(limit=limit, window_s=60, clock=ticker)


@pytest.fixture(params=["memory", "redis"])
def make(request: pytest.FixtureRequest):
    return memory_limiter if request.param == "memory" else redis_limiter


def test_limit_is_enforced_per_key_with_retry_after(make):
    ticker = Ticker()
    limiter = make(3, ticker)
    for _ in range(3):
        limiter.check("ip-a")
    with pytest.raises(RateLimitedError) as info:
        limiter.check("ip-a")
    assert info.value.extensions["retry_after_s"] == 61
    limiter.check("ip-b")  # other keys are independent


def test_window_slides(make):
    ticker = Ticker()
    limiter = make(2, ticker)
    limiter.check("k")
    ticker.now += 30
    limiter.check("k")
    with pytest.raises(RateLimitedError) as info:
        limiter.check("k")
    assert info.value.extensions["retry_after_s"] == 31  # the first hit leaves the window at +60 s
    ticker.now += 30.5
    limiter.check("k")  # the first hit has left the window
    with pytest.raises(RateLimitedError):
        limiter.check("k")


def test_zero_disables_limiting(make):
    limiter = make(0, Ticker())
    for _ in range(100):
        limiter.check("k")


def test_replicas_share_one_redis_window():
    server = fakeredis.FakeServer()
    ticker = Ticker()
    replicas = [redis_limiter(3, ticker, fakeredis.FakeRedis(server=server)) for _ in range(3)]
    for replica in replicas:
        replica.check("ip")
    with pytest.raises(RateLimitedError):
        replicas[0].check("ip")  # a per-process limiter would still allow 6 more


def test_redis_limiter_uses_the_redis_clock_by_default():
    limiter = RedisSlidingWindowLimiter(fakeredis.FakeRedis(), limit=1, window_s=60)
    limiter.check("k")
    with pytest.raises(RateLimitedError) as info:
        limiter.check("k")
    assert 1 <= info.value.extensions["retry_after_s"] <= 61
    assert limiter.backend == "redis"


def unreachable_redis() -> Redis:
    return Redis(host="127.0.0.1", port=1, socket_timeout=0.2, socket_connect_timeout=0.2, retry=Retry(NoBackoff(), 0))


def test_unreachable_redis_falls_back_to_memory_and_warns_once():
    ticker = Ticker()
    limiter = redis_limiter(2, ticker, unreachable_redis())
    with structlog.testing.capture_logs() as logs:
        limiter.check("k")
        limiter.check("k")
        with pytest.raises(RateLimitedError):  # the fallback still limits
            limiter.check("k")
    warnings = [e for e in logs if e["log_level"] == "warning"]
    assert [e["event"] for e in warnings] == ["rate_limit_redis_unavailable"]
    assert limiter.backend == "memory (redis unavailable)"
    ticker.now += REDIS_RETRY_AFTER_S + 1
    assert limiter.backend == "redis"  # Redis is tried again after the pause


def test_redis_recovery_is_logged():
    ticker = Ticker()
    server = fakeredis.FakeServer()
    server.connected = False
    limiter = redis_limiter(5, ticker, fakeredis.FakeRedis(server=server))
    with structlog.testing.capture_logs() as logs:
        limiter.check("k")
        server.connected = True
        ticker.now += REDIS_RETRY_AFTER_S + 1
        limiter.check("k")
    assert [e["event"] for e in logs] == ["rate_limit_redis_unavailable", "rate_limit_redis_recovered"]


def test_build_limiter_picks_the_backend():
    assert build_limiter(limit=5, redis_url=None).backend == "memory"
    assert isinstance(build_limiter(limit=5, redis_url="redis://127.0.0.1:1/0"), RedisSlidingWindowLimiter)


def test_api_keeps_working_and_limiting_when_redis_is_down(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'r.db').as_posix()}",
        auto_migrate=True,
        secret_key="ab" * 32,
        expiry_sweep_seconds=0,
        rate_limit_per_minute=2,
        redis_url="redis://127.0.0.1:1/0",
    )
    container = build_container(settings, clock=FakeClock())
    with TestClient(create_app(container=container)) as client:
        codes = [
            client.post("/api/test/start", json={"device_id": device_id(f"u{i}@x.io")}).status_code for i in range(3)
        ]
        ready = client.get("/readyz")
    container.close()
    assert codes == [201, 201, 429]
    assert ready.status_code == 200
    assert ready.json()["checks"]["rate_limiter"] == "memory (redis unavailable)"
