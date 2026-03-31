"""
routers/health.py  –  Health and readiness probes.
"""
from __future__ import annotations
from fastapi import APIRouter
from src.config.settings import get_settings
from src.models.response_models import HealthResponse
from src.utils.db import get_lakehouse
import structlog

router = APIRouter()
log = structlog.get_logger(__name__)


@router.get("/health", response_model=HealthResponse, include_in_schema=False)
async def health():
    settings = get_settings()
    checks: dict = {}
    # Quick Lakehouse ping
    try:
        get_lakehouse().query("SELECT 1 AS alive")
        checks["lakehouse"] = "ok"
    except Exception as e:
        checks["lakehouse"] = f"error: {e}"

    overall = "healthy" if all(v == "ok" for v in checks.values()) else "degraded"
    return HealthResponse(
        status=overall,
        version=settings.app_version,
        environment=settings.app_env,
        checks=checks,
    )


@router.get("/ready", include_in_schema=False)
async def ready():
    return {"ready": True}
