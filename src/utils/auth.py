"""
auth.py  –  API key and JWT authentication for the Upstream API.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

import structlog
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from src.config.settings import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

_api_key_header = APIKeyHeader(name=settings.api_key_header, auto_error=False)
_bearer_scheme = HTTPBearer(auto_error=False)
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_api_key(api_key: str = Security(_api_key_header)) -> str:
    """FastAPI dependency: validates X-API-Key header."""
    if api_key and api_key in settings.api_keys:
        return api_key
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key.",
        headers={"WWW-Authenticate": "ApiKey"},
    )


def create_access_token(subject: str, extra: Optional[dict] = None) -> str:
    payload = {
        "sub": subject,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes),
        **(extra or {}),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token invalid or expired: {exc}",
        )


def verify_jwt(
    credentials: HTTPAuthorizationCredentials = Security(_bearer_scheme),
) -> dict:
    """FastAPI dependency: validates Bearer JWT."""
    if not credentials:
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    return decode_token(credentials.credentials)


def get_current_caller(
    api_key: Optional[str] = Security(_api_key_header),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(_bearer_scheme),
) -> str:
    """Accepts either API key OR JWT — flexible auth dependency."""
    if api_key and api_key in settings.api_keys:
        return f"apikey:{api_key[:8]}..."
    if credentials:
        payload = decode_token(credentials.credentials)
        return payload.get("sub", "unknown")
    raise HTTPException(status_code=401, detail="Authentication required.")
