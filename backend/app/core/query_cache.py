"""
Query Result Caching Module

Provides caching for expensive database queries to reduce database load
and improve response times for frequently accessed data.
"""

import hashlib
import json
import logging
import sys
import time
from collections import OrderedDict
from functools import wraps
from typing import Any, Callable, Dict, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_CACHE_SIZE = 200
MAX_ENTRY_SIZE_BYTES = 512 * 1024

_query_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()


def get_cache_key(prefix: str, *args, **kwargs) -> str:
    key_data = {
        "prefix": prefix,
        "args": [str(arg) for arg in args],
        "kwargs": {k: str(v) for k, v in kwargs.items()}
    }
    key_string = json.dumps(key_data, sort_keys=True)
    return f"{prefix}:{hashlib.md5(key_string.encode()).hexdigest()}"


def _estimate_size(obj: Any) -> int:
    try:
        return sys.getsizeof(json.dumps(obj, default=str))
    except Exception:
        return sys.getsizeof(obj)


def _cleanup_cache():
    current_time = time.time()
    expired_keys = [
        key for key, entry in _query_cache.items()
        if current_time - entry["timestamp"] > entry.get("ttl", 300)
    ]
    for key in expired_keys:
        del _query_cache[key]

    while len(_query_cache) > MAX_CACHE_SIZE:
        _query_cache.popitem(last=False)

    if expired_keys or len(_query_cache) > MAX_CACHE_SIZE * 0.8:
        logger.debug(
            f"Cache cleanup: removed {len(expired_keys)} expired, "
            f"{len(_query_cache)} entries remaining"
        )


def cached_query(ttl_seconds: int = 300, key_prefix: str = "query"):
    """
    Decorator to cache database query results.

    Args:
        ttl_seconds: Time to live in seconds (default: 5 minutes)
        key_prefix: Prefix for cache key
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            cache_key = get_cache_key(key_prefix, *args, **kwargs)

            if cache_key in _query_cache:
                cached_entry = _query_cache[cache_key]
                if time.time() - cached_entry["timestamp"] < cached_entry.get("ttl", ttl_seconds):
                    _query_cache.move_to_end(cache_key)
                    logger.debug(f"Cache hit for {cache_key}")
                    return cached_entry["data"]
                else:
                    del _query_cache[cache_key]

            result = await func(*args, **kwargs)

            entry_size = _estimate_size(result)
            if entry_size <= MAX_ENTRY_SIZE_BYTES:
                _query_cache[cache_key] = {
                    "data": result,
                    "timestamp": time.time(),
                    "ttl": ttl_seconds,
                }
                _cleanup_cache()
            else:
                logger.debug(
                    f"Skipping cache for {cache_key}: result size {entry_size} exceeds limit"
                )

            return result

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            cache_key = get_cache_key(key_prefix, *args, **kwargs)

            if cache_key in _query_cache:
                cached_entry = _query_cache[cache_key]
                if time.time() - cached_entry["timestamp"] < cached_entry.get("ttl", ttl_seconds):
                    _query_cache.move_to_end(cache_key)
                    logger.debug(f"Cache hit for {cache_key}")
                    return cached_entry["data"]
                else:
                    del _query_cache[cache_key]

            result = func(*args, **kwargs)

            entry_size = _estimate_size(result)
            if entry_size <= MAX_ENTRY_SIZE_BYTES:
                _query_cache[cache_key] = {
                    "data": result,
                    "timestamp": time.time(),
                    "ttl": ttl_seconds,
                }
                _cleanup_cache()
            else:
                logger.debug(
                    f"Skipping cache for {cache_key}: result size {entry_size} exceeds limit"
                )

            return result

        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


def invalidate_cache(key_prefix: str = None):
    if key_prefix:
        keys_to_remove = [key for key in _query_cache.keys() if key.startswith(key_prefix)]
        for key in keys_to_remove:
            del _query_cache[key]
        logger.info(f"Invalidated {len(keys_to_remove)} cache entries with prefix '{key_prefix}'")
    else:
        count = len(_query_cache)
        _query_cache.clear()
        logger.info(f"Invalidated all {count} cache entries")


def get_cache_stats() -> Dict[str, Any]:
    current_time = time.time()

    total_entries = len(_query_cache)
    expired_entries = 0
    estimated_bytes = 0
    for entry in _query_cache.values():
        ttl = entry.get("ttl", 300)
        if current_time - entry["timestamp"] > ttl:
            expired_entries += 1
        estimated_bytes += _estimate_size(entry["data"])

    return {
        "total_entries": total_entries,
        "expired_entries": expired_entries,
        "active_entries": total_entries - expired_entries,
        "max_entries": MAX_CACHE_SIZE,
        "estimated_size_bytes": estimated_bytes,
        "estimated_size_mb": round(estimated_bytes / (1024 * 1024), 2),
    }
