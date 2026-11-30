"""Sliding-window rate limiting for the unauthenticated endpoints.

``POST /api/test/start`` and ``POST /api/admin/login`` are limited per client
IP. Two implementations share the :class:`RateLimiter` protocol:

* :class:`SlidingWindowLimiter` keeps the window in process memory. With
  several replicas the effective limit is ``replicas x limit``.
* :class:`RedisSlidingWindowLimiter` keeps it in Redis (one sorted set per
  key, updated by a Lua script, so check-and-add is atomic across replicas)
  and is used when ``PLACEMENT_REDIS_URL`` is set.

A rate limiter is a safety net, never a reason to fail a request: when Redis
cannot be reached the Redis limiter falls back to the in-memory one, logs one
WARNING for the outage, and tries Redis again after a short pause.

The limit is only as good as the client address it is keyed on; see ADR 0007
on ``X-Forwarded-For``.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from typing import Protocol

import structlog
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from placement.errors import RateLimitedError

MAX_TRACKED_KEYS = 10_000
REDIS_RETRY_AFTER_S = 30.0
REDIS_KEY_PREFIX = "placement:ratelimit:"

log = structlog.get_logger(__name__)

Clock = Callable[[], float]
"""Seconds on a monotonic (memory) or shared wall (Redis) time line."""


class RateLimiter(Protocol):
    def check(self, key: str) -> None:
        """Count one hit for ``key``; raise RateLimitedError when over the limit."""
        ...

    @property
    def backend(self) -> str:
        """Where the windows live right now (for readiness and logs)."""
        ...


def _retry_after(oldest: float, window_s: float, now: float) -> int:
    return max(1, int(oldest + window_s - now) + 1)


class SlidingWindowLimiter:
    """In-process sliding window (``limit`` hits per ``window_s`` seconds per key; 0 disables)."""

    def __init__(self, *, limit: int, window_s: float = 60.0, clock: Clock = time.monotonic) -> None:
        self._limit = limit
        self._window = window_s
        self._clock = clock
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def backend(self) -> str:
        return "memory"

    def check(self, key: str) -> None:
        if self._limit <= 0:
            return
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = self._hits[key] = deque()
            self._hits.move_to_end(key)
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= self._limit:
                raise RateLimitedError(
                    "too many requests; try again later",
                    extensions={"retry_after_s": _retry_after(hits[0], self._window, now)},
                )
            hits.append(now)
            while len(self._hits) > MAX_TRACKED_KEYS:
                self._hits.popitem(last=False)


# KEYS[1] = window key. ARGV = limit, window in ms, a unique member, and "now" in ms (empty: use the Redis clock,
# which all replicas share). Returns {1, 0} when the hit is counted, {0, oldest_ms, now_ms} when over the limit.
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local now = tonumber(ARGV[4])
if not now then
  local t = redis.call('TIME')
  now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
end
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
if redis.call('ZCARD', key) >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, tonumber(oldest[2]), now}
end
redis.call('ZADD', key, now, ARGV[3])
redis.call('PEXPIRE', key, window)
return {1, 0, now}
"""


class RedisSlidingWindowLimiter:
    """Sliding window shared by every replica through Redis, with an in-memory fallback."""

    def __init__(
        self,
        client: Redis,
        *,
        limit: int,
        window_s: float = 60.0,
        fallback: SlidingWindowLimiter | None = None,
        clock_ms: Callable[[], int] | None = None,
        monotonic: Clock = time.monotonic,
    ) -> None:
        self._client = client
        self._limit = limit
        self._window_ms = int(window_s * 1000)
        self._fallback = fallback or SlidingWindowLimiter(limit=limit, window_s=window_s)
        self._clock_ms = clock_ms
        self._monotonic = monotonic
        self._script = client.register_script(_SLIDING_WINDOW_LUA)
        self._down_until = 0.0
        self._outage_logged = False
        self._lock = threading.Lock()

    @property
    def backend(self) -> str:
        return "memory (redis unavailable)" if self._monotonic() < self._down_until else "redis"

    def check(self, key: str) -> None:
        if self._limit <= 0:
            return
        if self._monotonic() < self._down_until:
            self._fallback.check(key)
            return
        try:
            now = "" if self._clock_ms is None else str(self._clock_ms())
            member = f"{now or 'r'}-{secrets.token_hex(6)}"
            result = self._script(keys=[REDIS_KEY_PREFIX + key], args=[self._limit, self._window_ms, member, now])
        except RedisError as exc:
            self._mark_down(exc)
            self._fallback.check(key)
            return
        self._mark_up()
        allowed, oldest_ms, now_ms = (int(v) for v in result)
        if not allowed:
            raise RateLimitedError(
                "too many requests; try again later",
                extensions={"retry_after_s": _retry_after(oldest_ms / 1000, self._window_ms / 1000, now_ms / 1000)},
            )

    def _mark_down(self, exc: RedisError) -> None:
        with self._lock:
            self._down_until = self._monotonic() + REDIS_RETRY_AFTER_S
            if not self._outage_logged:
                self._outage_logged = True
                log.warning("rate_limit_redis_unavailable", error_type=type(exc).__name__, fallback="memory")

    def _mark_up(self) -> None:
        if self._outage_logged:
            with self._lock:
                if self._outage_logged:
                    self._outage_logged = False
                    log.info("rate_limit_redis_recovered")


def build_limiter(*, limit: int, redis_url: str | None) -> RateLimiter:
    """The Redis limiter when a URL is configured, else the in-memory one."""
    memory = SlidingWindowLimiter(limit=limit)
    if not redis_url:
        return memory
    # No client-side retries: redis-py's default backoff turns one outage into seconds of latency per request.
    # The limiter's own pause (REDIS_RETRY_AFTER_S) decides when Redis is tried again.
    client = Redis.from_url(
        redis_url,
        socket_timeout=0.25,
        socket_connect_timeout=0.25,
        health_check_interval=30,
        retry=Retry(NoBackoff(), 0),
    )
    return RedisSlidingWindowLimiter(client, limit=limit, fallback=memory)
