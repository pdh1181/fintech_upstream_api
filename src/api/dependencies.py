"""
dependencies.py
---------------
FastAPI dependency injection helpers shared across all routers.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Query, status

from src.config.settings import Settings, get_settings
from src.utils.auth import get_current_caller
from src.utils.db import get_lakehouse, LakehouseClient


def get_db() -> LakehouseClient:
    """DI: Returns the singleton lakehouse client."""
    return get_lakehouse()


def pagination(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(50, ge=1, le=1000, description="Records per page"),
) -> dict:
    """DI: Validated pagination parameters."""
    return {"page": page, "page_size": page_size}


def require_admin_key(
    caller: str = Depends(get_current_caller),
    settings: Settings = Depends(get_settings),
) -> str:
    """
    DI: Restricts an endpoint to callers whose API key starts with 'admin-'.
    Useful for write or privileged endpoints.
    """
    if not caller.startswith("apikey:admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin API key required for this operation.",
        )
    return caller


# Type aliases for cleaner router signatures
DB = Annotated[LakehouseClient, Depends(get_db)]
Caller = Annotated[str, Depends(get_current_caller)]
Pagination = Annotated[dict, Depends(pagination)]
