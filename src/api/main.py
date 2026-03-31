"""
main.py  –  FastAPI application factory for the Upstream API.
"""
from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routers import compliance, customers, health, risk, transactions, stream
from src.config.settings import get_settings
from src.utils.logging import configure_logging

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log.info("upstream_api_starting", version=get_settings().app_version)
    yield
    log.info("upstream_api_shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="FinTech Upstream API",
        description=(
            "Reads from the fintech data lakehouse and serves enriched financial data "
            "to downstream consumers via versioned REST endpoints and SSE streams."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Request ID & timing middleware ────────────────────────────────
    @app.middleware("http")
    async def request_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
        log.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            elapsed_ms=elapsed_ms,
        )
        return response

    # ── Global exception handler ──────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        log.error("unhandled_exception", error=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error. Request ID logged for investigation."},
        )

    # ── Routers ────────────────────────────────────────────────────────
    prefix = "/v1"
    app.include_router(health.router, tags=["Health"])
    app.include_router(transactions.router, prefix=f"{prefix}/transactions", tags=["Transactions"])
    app.include_router(customers.router, prefix=f"{prefix}/customers", tags=["Customers"])
    app.include_router(risk.router, prefix=f"{prefix}/risk", tags=["Risk"])
    app.include_router(compliance.router, prefix=f"{prefix}/compliance", tags=["Compliance"])
    app.include_router(stream.router, prefix=f"{prefix}/stream", tags=["Streaming"])

    return app


app = create_app()
