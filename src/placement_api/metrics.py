"""Prometheus metrics: domain events (the :class:`Telemetry` port) and HTTP traffic.

Each application instance owns its registry, so tests can build many apps in
one process. Run one worker process per container and scale with replicas;
Prometheus scrapes and aggregates every replica.
"""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from placement.models import SessionStatus

DURATION_BUCKETS = (60, 120, 300, 480, 600, 900, 1200, 1800, 2700, 3600, 7200)
THETA_BUCKETS = (-3.0, -2.5, -2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


class PrometheusTelemetry:
    def __init__(self) -> None:
        self.registry = CollectorRegistry(auto_describe=True)
        self.test_duration = Histogram(
            "placement_test_duration_seconds",
            "Wall-clock time from start to close of a test session.",
            ["status"],
            buckets=DURATION_BUCKETS,
            registry=self.registry,
        )
        self.item_exposure = Counter(
            "placement_item_exposure_total",
            "Times an item was shown and answered (changes excluded).",
            ["item_id"],
            registry=self.registry,
        )
        self.theta = Histogram(
            "placement_theta_distribution",
            "Final ability estimates (EAP theta) of scored sessions.",
            buckets=THETA_BUCKETS,
            registry=self.registry,
        )
        self.session_status = Counter(
            "placement_session_status_total",
            "Closed sessions by final status.",
            ["status"],
            registry=self.registry,
        )
        self.sessions_started = Counter(
            "placement_sessions_started_total",
            "Sessions started or resumed.",
            ["mode", "resumed"],
            registry=self.registry,
        )
        self.answer_changes = Counter(
            "placement_answer_changes_total",
            "Answers changed by going back within a part.",
            registry=self.registry,
        )
        self.http_requests = Counter(
            "placement_http_requests_total",
            "HTTP requests by route template and status.",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.http_latency = Histogram(
            "placement_http_request_duration_seconds",
            "HTTP request latency by route template.",
            ["method", "route"],
            buckets=LATENCY_BUCKETS,
            registry=self.registry,
        )

    # ---- Telemetry port -----------------------------------------------------------------

    def session_started(self, *, mode: str, resumed: bool) -> None:
        self.sessions_started.labels(mode=mode, resumed=str(resumed).lower()).inc()

    def answer_recorded(self, *, item_id: str, changed: bool) -> None:
        if changed:
            self.answer_changes.inc()
        else:
            self.item_exposure.labels(item_id=item_id).inc()

    def session_finished(self, *, status: SessionStatus, duration_s: float, theta: float | None) -> None:
        self.session_status.labels(status=status).inc()
        if duration_s > 0:
            self.test_duration.labels(status=status).observe(duration_s)
        if theta is not None:
            self.theta.observe(theta)

    # ---- HTTP -----------------------------------------------------------------------------

    def observe_request(self, *, method: str, route: str, status: int, seconds: float) -> None:
        self.http_requests.labels(method=method, route=route, status=str(status)).inc()
        self.http_latency.labels(method=method, route=route).observe(seconds)

    def render(self) -> bytes:
        return generate_latest(self.registry)
