"""A small sliding-window rate limiter for the unauthenticated endpoints.

It protects ``POST /api/test/start`` and ``POST /api/admin/login`` per
client IP within one process. With several replicas the effective limit is
``replicas x limit``; a global limit belongs in the gateway (or a shared store
such as Redis) and is outside this service's scope.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque

from placement.errors import RateLimitedError

MAX_TRACKED_KEYS = 10_000


class SlidingWindowLimiter:
    def __init__(self, *, limit: int, window_s: float = 60.0) -> None:
        self._limit = limit
        self._window = window_s
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        """Count one hit for ``key``; raise RateLimitedError when over the limit (0 disables)."""
        if self._limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = self._hits[key] = deque()
            self._hits.move_to_end(key)
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= self._limit:
                retry = max(1, int(hits[0] + self._window - now) + 1)
                raise RateLimitedError("too many requests; try again later", extensions={"retry_after_s": retry})
            hits.append(now)
            while len(self._hits) > MAX_TRACKED_KEYS:
                self._hits.popitem(last=False)
