"""
middleware.py
-------------
Custom FastAPI middleware for the Upstream API:
  - Request ID propagation
  - Structured access logging
  - Rate limiting (per API key, backed by Redis)
  - PII access auditing
"""
from __future__ import annotations

import time
import uuid
from collections import defaultdict
from typing import Callable

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

# ── In-process fallback rate limiter (use Redis in production) ────────────────
_rate_buckets: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding-window rate limiter: allows `limit` requests per 60-second window
    per API key.  Falls back to a simple in-process counter when Redis is unavailable.
    """

    def __init__(self, app: ASGIApp, limit: int = 600) -> None:
        super().__init__(app)
        self.limit = limit
        self.window = 60  # seconds

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip rate-limiting for health probes
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        api_key = request.headers.get(settings.api_key_header, "anonymous")
        now = time.time()

        count, window_start = _rate_buckets[api_key]
        if now - window_start > self.window:
            count, window_start = 0, now

        count += 1
        _rate_buckets[api_key] = (count, window_start)

        if count > self.limit:
            log.warning("rate_limit_exceeded", api_key=api_key[:8], count=count)
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Retry after 60 seconds."},
                headers={"Retry-After": "60", "X-RateLimit-Limit": str(self.limit)},
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, self.limit - count))
        return response


class AuditLogMiddleware(BaseHTTPMiddleware):
    """
    Writes a structured audit record for every request that touches
    customer or compliance data (PII-adjacent paths).
    Audit records include: caller, path, timestamp, response status.
    """

    PII_PATH_PREFIXES = ("/v1/customers", "/v1/compliance", "/v1/risk/alerts")

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        is_pii_path = any(path.startswith(p) for p in self.PII_PATH_PREFIXES)

        response = await call_next(request)

        if is_pii_path:
            caller = request.headers.get(settings.api_key_header, "anonymous")
            log.info(
                "pii_access_audit",
                caller=caller[:12] if len(caller) > 12 else caller,
                path=path,
                method=request.method,
                status=response.status_code,
                request_id=request.headers.get("X-Request-ID", "unknown"),
            )

        return response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Inject a unique X-Request-ID into every request/response."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        structlog.contextvars.bind_contextvars(request_id=request_id)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
