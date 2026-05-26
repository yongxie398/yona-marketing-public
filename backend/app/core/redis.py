import os
import logging
from typing import Optional
from redis import asyncio as aioredis
import redis as redis_sync

logger = logging.getLogger(__name__)

_async_pool: Optional[aioredis.Redis] = None
_sync_pool: Optional[redis_sync.Redis] = None


def _get_redis_url() -> Optional[str]:
    redis_cloud_host = os.getenv("REDIS_CLOUD_HOST", "")
    redis_cloud_password = os.getenv("REDIS_CLOUD_PASSWORD", "")
    redis_url = os.getenv("REDIS_URL", "")

    if redis_cloud_host and redis_cloud_password:
        redis_cloud_port = os.getenv("REDIS_CLOUD_PORT", "6379")
        redis_cloud_username = os.getenv("REDIS_CLOUD_USERNAME", "default")
        return f"redis://{redis_cloud_username}:{redis_cloud_password}@{redis_cloud_host}:{redis_cloud_port}"

    if redis_url:
        return redis_url

    return None


def get_async_redis() -> Optional[aioredis.Redis]:
    global _async_pool
    if _async_pool is not None:
        return _async_pool

    redis_url = _get_redis_url()
    if not redis_url:
        return None

    try:
        _async_pool = aioredis.from_url(
            redis_url,
            encoding="utf8",
            decode_responses=True,
            max_connections=5,
        )
        logger.info("Shared async Redis pool created (max_connections=5)")
        return _async_pool
    except Exception as e:
        logger.warning(f"Failed to create shared async Redis pool: {e}")
        return None


def get_sync_redis() -> Optional[redis_sync.Redis]:
    global _sync_pool
    if _sync_pool is not None:
        return _sync_pool

    redis_url = _get_redis_url()
    if not redis_url:
        return None

    try:
        _sync_pool = redis_sync.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            retry_on_timeout=True,
            max_connections=5,
        )
        logger.info("Shared sync Redis pool created (max_connections=5)")
        return _sync_pool
    except Exception as e:
        logger.warning(f"Failed to create shared sync Redis pool: {e}")
        return None


async def check_redis_health() -> dict:
    async_info = {"available": False, "error": None}
    sync_info = {"available": False, "error": None}

    try:
        pool = get_async_redis()
        if pool:
            await pool.ping()
            async_info["available"] = True
            info = await pool.info("clients")
            async_info["connected_clients"] = info.get("connected_clients")
            async_info["max_clients"] = info.get("maxclients")
            pool_stats = pool.pool_stats if hasattr(pool, 'pool_stats') else {}
            async_info["pool_stats"] = pool_stats
    except Exception as e:
        async_info["error"] = str(e)

    try:
        if _sync_pool is not None:
            pool = _sync_pool
            pool.ping()
            sync_info["available"] = True
            info = pool.info("clients")
            sync_info["connected_clients"] = info.get("connected_clients")
            sync_info["max_clients"] = info.get("maxclients")
        else:
            sync_info["available"] = False
            sync_info["error"] = "Sync pool not initialized"
    except Exception as e:
        sync_info["error"] = str(e)

    return {"async": async_info, "sync": sync_info}


async def close_redis_pools():
    global _async_pool, _sync_pool

    if _async_pool:
        try:
            await _async_pool.aclose()
            logger.info("Shared async Redis pool closed")
        except Exception as e:
            logger.warning(f"Error closing async Redis pool: {e}")
        _async_pool = None

    if _sync_pool:
        try:
            _sync_pool.close()
            logger.info("Shared sync Redis pool closed")
        except Exception as e:
            logger.warning(f"Error closing sync Redis pool: {e}")
        _sync_pool = None
