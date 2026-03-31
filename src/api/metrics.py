"""
metrics.py
----------
Lightweight Prometheus-compatible metrics for the Upstream API.
Exposes a /metrics endpoint when prometheus-client is installed.
Falls back to no-op counters when the library is absent (dev/test).
"""
from __future__ import annotations

import time
from typing import Callable

from fastapi import Request, Response

try:
    from prometheus_client import (
        Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
    )
    PROM_AVAILABLE = True
except ImportError:
    PROM_AVAILABLE = False

# ── Metric definitions ────────────────────────────────────────────────────────

if PROM_AVAILABLE:
    REQUEST_COUNT = Counter(
        "upstream_api_requests_total",
        "Total HTTP requests",
        ["method", "endpoint", "status_code"],
    )
    REQUEST_LATENCY = Histogram(
        "upstream_api_request_duration_seconds",
        "Request latency in seconds",
        ["method", "endpoint"],
        buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    )
    LAKEHOUSE_QUERY_LATENCY = Histogram(
        "upstream_lakehouse_query_duration_seconds",
        "Lakehouse query latency",
        ["query_type"],
    )
    CACHE_HITS = Counter("upstream_cache_hits_total", "Cache hits", ["endpoint"])
    CACHE_MISSES = Counter("upstream_cache_misses_total", "Cache misses", ["endpoint"])
    ACTIVE_CONNECTIONS = Gauge("upstream_active_connections", "Active HTTP connections")
else:
    class _Noop:
        def labels(self, **_): return self
        def inc(self, *_): pass
        def observe(self, *_): pass
        def set(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass

    REQUEST_COUNT = _Noop()
    REQUEST_LATENCY = _Noop()
    LAKEHOUSE_QUERY_LATENCY = _Noop()
    CACHE_HITS = _Noop()
    CACHE_MISSES = _Noop()
    ACTIVE_CONNECTIONS = _Noop()


# ── Middleware helper ─────────────────────────────────────────────────────────

async def metrics_middleware(request: Request, call_next: Callable) -> Response:
    """Record per-request latency and status code metrics."""
    if request.url.path == "/metrics":
        return await call_next(request)

    ACTIVE_CONNECTIONS.inc()
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start

    endpoint = request.url.path
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=endpoint,
        status_code=response.status_code,
    ).inc()
    REQUEST_LATENCY.labels(method=request.method, endpoint=endpoint).observe(duration)
    ACTIVE_CONNECTIONS.dec()
    return response


# ── /metrics endpoint ─────────────────────────────────────────────────────────

from fastapi import APIRouter

metrics_router = APIRouter()


@metrics_router.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    if not PROM_AVAILABLE:
        return Response(content="# prometheus_client not installed\n", media_type="text/plain")
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
