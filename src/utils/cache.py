"""
cache.py  –  Redis cache helpers for the Upstream API.
Falls back to a simple in-memory dict for local dev when Redis is unavailable.
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Optional

import structlog

log = structlog.get_logger(__name__)

try:
    import redis
    _redis_client: Optional[redis.Redis] = None

    def _get_redis() -> redis.Redis:
        global _redis_client
        if _redis_client is None:
            from src.config.settings import get_settings
            _redis_client = redis.from_url(get_settings().redis_url, decode_responses=True)
        return _redis_client

    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False

_local_cache: dict[str, tuple[Any, float]] = {}   # key → (value, expiry_epoch)


def cache_get(key: str) -> Optional[Any]:
    if REDIS_AVAILABLE:
        try:
            raw = _get_redis().get(key)
            return json.loads(raw) if raw else None
        except Exception:
            pass
    entry = _local_cache.get(key)
    if entry and entry[1] > time.time():
        return entry[0]
    return None


def cache_set(key: str, value: Any, ttl: int = 300) -> None:
    serialised = json.dumps(value, default=str)
    if REDIS_AVAILABLE:
        try:
            _get_redis().setex(key, ttl, serialised)
            return
        except Exception:
            pass
    _local_cache[key] = (json.loads(serialised), time.time() + ttl)


def cache_delete(key: str) -> None:
    if REDIS_AVAILABLE:
        try:
            _get_redis().delete(key)
        except Exception:
            pass
    _local_cache.pop(key, None)


def cached(key_fn: Callable[..., str], ttl: int = 300):
    """
    Decorator that caches the return value of a function.
    key_fn receives the same args/kwargs and must return a string cache key.
    """
    def decorator(func: Callable) -> Callable:
        async def wrapper(*args, **kwargs):
            key = key_fn(*args, **kwargs)
            hit = cache_get(key)
            if hit is not None:
                log.debug("cache_hit", key=key)
                return hit
            result = await func(*args, **kwargs)
            cache_set(key, result, ttl)
            return result
        return wrapper
    return decorator
