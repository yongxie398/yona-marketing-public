"""Rate limiting utilities for API endpoints (in-memory with optional Redis backend)"""
import time
from enum import Enum
from typing import Dict, Tuple, Optional, Callable, Union
from functools import wraps
from fastapi import HTTPException, Request, Response
from starlette.types import ASGIApp, Scope, Receive, Send
import logging
import json
import os

logger = logging.getLogger(__name__)


def _get_redis_url() -> Optional[str]:
    return os.getenv("REDIS_URL") or None


def _is_rate_limit_redis_enabled() -> bool:
    return os.getenv("RATE_LIMIT_USE_REDIS", "false").lower() in ("true", "1", "yes")


class RateLimitTier(Enum):
    GENERAL = "general"
    AUTH = "auth"
    WEBHOOK = "webhook"
    DASHBOARD = "dashboard"


class RateLimitExceeded(HTTPException):
    def __init__(self, detail: str = "Rate limit exceeded", retry_after: int = 60):
        super().__init__(status_code=429, detail=detail)
        self.retry_after = retry_after


class RateLimitConfig:
    TIERS: Dict[RateLimitTier, Tuple[int, int]] = {
        RateLimitTier.GENERAL: (100, 60),
        RateLimitTier.AUTH: (10, 60),
        RateLimitTier.WEBHOOK: (1000, 60),
        RateLimitTier.DASHBOARD: (200, 1),
    }

    PATH_TIERS: Dict[str, RateLimitTier] = {
        "/api/v1/auth/": RateLimitTier.AUTH,
        "/api/v1/login": RateLimitTier.AUTH,
        "/api/v1/register": RateLimitTier.AUTH,
        "/api/v1/token": RateLimitTier.AUTH,
        "/api/v1/events": RateLimitTier.WEBHOOK,
        "/api/v1/stores/": RateLimitTier.WEBHOOK,
        "/api/v1/webhooks/": RateLimitTier.WEBHOOK,
        "/webhooks/": RateLimitTier.WEBHOOK,
        "/api/v1/analytics/": RateLimitTier.DASHBOARD,
        "/api/v1/ai/": RateLimitTier.DASHBOARD,
        "/api/v1/billing/stores/": RateLimitTier.DASHBOARD,
    }


class RateLimiter:
    """In-memory rate limiter with fixed window algorithm"""

    MAX_LOCAL_STORAGE_SIZE = 10000

    def __init__(self):
        self._local_storage: Dict[str, Tuple[int, float]] = {}
        self._cleanup_interval = 300
        self._last_cleanup = time.time()
        self._config = RateLimitConfig()

    def _cleanup_local_storage(self):
        current_time = time.time()
        if current_time - self._last_cleanup < self._cleanup_interval:
            return

        expired_keys = [
            key for key, (_, reset_time) in self._local_storage.items()
            if current_time > reset_time
        ]
        for key in expired_keys:
            del self._local_storage[key]

        while len(self._local_storage) > self.MAX_LOCAL_STORAGE_SIZE:
            oldest_key = next(iter(self._local_storage))
            del self._local_storage[oldest_key]

        self._last_cleanup = current_time
        if expired_keys:
            logger.debug(f"Rate limiter cleanup: removed {len(expired_keys)} expired entries")

    def _get_tier_for_path(self, path: str) -> RateLimitTier:
        for prefix, tier in self._config.PATH_TIERS.items():
            if path.startswith(prefix):
                return tier
        return RateLimitTier.GENERAL

    def _get_client_identifier(self, request: Request, tier: RateLimitTier) -> str:
        client_ip = self._get_client_ip(request)

        if tier == RateLimitTier.WEBHOOK:
            shop_domain = self._get_shop_domain(request)
            if shop_domain:
                return f"webhook:{shop_domain}"

        if tier == RateLimitTier.DASHBOARD:
            store_id = self._get_store_id_from_path(request)
            if store_id:
                return f"dashboard:{store_id}"

        return f"ip:{client_ip}"

    def _get_client_ip(self, request: Request) -> str:
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        if request.client:
            return request.client.host

        return "unknown"

    def _get_shop_domain(self, request: Request) -> Optional[str]:
        shop = request.query_params.get("shop")
        if shop:
            return shop

        shop_header = request.headers.get("X-Shopify-Shop-Domain")
        if shop_header:
            return shop_header

        return None

    def _get_store_id_from_path(self, request: Request) -> Optional[str]:
        path = request.url.path

        patterns = [
            "/api/v1/analytics/",
            "/api/v1/ai/",
            "/api/v1/billing/stores/",
        ]

        for prefix in patterns:
            if path.startswith(prefix):
                remainder = path[len(prefix):]
                store_id = remainder.split("/")[0]
                if store_id and len(store_id) >= 8:
                    return store_id

        return None

    def is_allowed(
        self,
        key: str,
        max_requests: int,
        window_seconds: int
    ) -> Tuple[bool, int, int, int]:
        self._cleanup_local_storage()

        current_time = time.time()

        if key in self._local_storage:
            count, reset_time = self._local_storage[key]

            if current_time > reset_time:
                self._local_storage[key] = (1, current_time + window_seconds)
                return True, max_requests - 1, 0, int(current_time + window_seconds)

            if count < max_requests:
                self._local_storage[key] = (count + 1, reset_time)
                remaining = max_requests - count - 1
                return True, max(0, remaining), 0, int(reset_time)
            else:
                retry_after = int(reset_time - current_time)
                return False, 0, max(0, retry_after), int(reset_time)
        else:
            reset_time = current_time + window_seconds
            self._local_storage[key] = (1, reset_time)
            return True, max_requests - 1, 0, int(reset_time)

    def check_rate_limit(self, request: Request) -> Tuple[bool, Dict[str, int], int]:
        tier = self._get_tier_for_path(request.url.path)
        max_requests, window_seconds = self._config.TIERS[tier]

        client_id = self._get_client_identifier(request, tier)
        key = f"{tier.value}:{client_id}"

        is_allowed, remaining, retry_after, reset_timestamp = self.is_allowed(
            key, max_requests, window_seconds
        )

        headers = {
            "X-RateLimit-Limit": max_requests,
            "X-RateLimit-Remaining": max(0, remaining),
            "X-RateLimit-Reset": reset_timestamp,
        }

        if not is_allowed:
            headers["Retry-After"] = retry_after

        return is_allowed, headers, retry_after


class RedisRateLimiter:
    """Redis-backed rate limiter with fixed window algorithm"""

    FALLBACK_RETRY_INTERVAL = 30

    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        self._redis = None
        self._config = RateLimitConfig()
        self._local_fallback = RateLimiter()
        self._fallback_active = False
        self._last_fallback_time = 0.0

    async def _get_redis(self):
        if self._redis is None:
            try:
                from app.core.redis import get_async_redis
                shared = get_async_redis()
                if shared:
                    await shared.ping()
                    self._redis = shared
                    self._fallback_active = False
                    logger.info("Redis rate limiter using shared async pool")
                else:
                    from redis import asyncio as aioredis
                    self._redis = aioredis.from_url(
                        self._redis_url,
                        encoding="utf8",
                        decode_responses=True,
                        max_connections=3,
                    )
                    await self._redis.ping()
                    self._fallback_active = False
                    logger.info(f"Redis rate limiter connected to {self._redis_url}")
            except Exception as e:
                logger.warning(f"Failed to connect to Redis for rate limiting: {e}. Using in-memory fallback.")
                self._redis = None
                self._fallback_active = True
                self._last_fallback_time = time.time()
        return self._redis

    async def _try_reconnect(self):
        if not self._fallback_active:
            return
        now = time.time()
        if now - self._last_fallback_time < self.FALLBACK_RETRY_INTERVAL:
            return
        try:
            from app.core.redis import get_async_redis
            shared = get_async_redis()
            if shared:
                await shared.ping()
                self._redis = shared
                self._fallback_active = False
                logger.info("Redis rate limiter reconnected via shared pool after fallback")
                return
        except Exception:
            pass

        try:
            from redis import asyncio as aioredis
            redis = aioredis.from_url(
                self._redis_url,
                encoding="utf8",
                decode_responses=True,
                max_connections=3,
            )
            await redis.ping()
            self._redis = redis
            self._fallback_active = False
            logger.info("Redis rate limiter reconnected successfully after fallback")
        except Exception as e:
            self._last_fallback_time = now
            logger.debug(f"Redis reconnection attempt failed: {e}")

    def _get_tier_for_path(self, path: str) -> RateLimitTier:
        return self._local_fallback._get_tier_for_path(path)

    def _get_client_identifier(self, request: Request, tier: RateLimitTier) -> str:
        return self._local_fallback._get_client_identifier(request, tier)

    def _get_client_ip(self, request: Request) -> str:
        return self._local_fallback._get_client_ip(request)

    async def is_allowed_async(
        self,
        key: str,
        max_requests: int,
        window_seconds: int
    ) -> Tuple[bool, int, int, int]:
        if self._fallback_active:
            await self._try_reconnect()

        redis = await self._get_redis()
        if redis is None:
            return self._local_fallback.is_allowed(key, max_requests, window_seconds)

        try:
            current_time = int(time.time())
            window_key = f"ratelimit:{key}:{current_time // window_seconds}"

            pipe = redis.pipeline()
            pipe.incr(window_key)
            pipe.expire(window_key, window_seconds * 2)
            results = await pipe.execute()

            count = results[0]

            if count <= max_requests:
                remaining = max_requests - count
                reset_time = ((current_time // window_seconds) + 1) * window_seconds
                return True, remaining, 0, reset_time
            else:
                reset_time = ((current_time // window_seconds) + 1) * window_seconds
                retry_after = reset_time - current_time
                return False, 0, max(0, retry_after), reset_time
        except Exception as e:
            logger.warning(f"Redis rate limit error: {e}. Falling back to in-memory.")
            self._fallback_active = True
            self._redis = None
            return self._local_fallback.is_allowed(key, max_requests, window_seconds)

    def is_allowed(
        self,
        key: str,
        max_requests: int,
        window_seconds: int
    ) -> Tuple[bool, int, int, int]:
        return self._local_fallback.is_allowed(key, max_requests, window_seconds)

    def check_rate_limit(self, request: Request) -> Tuple[bool, Dict[str, int], int]:
        return self._local_fallback.check_rate_limit(request)

    async def check_rate_limit_async(self, request: Request) -> Tuple[bool, Dict[str, int], int]:
        tier = self._get_tier_for_path(request.url.path)
        max_requests, window_seconds = self._config.TIERS[tier]

        client_id = self._get_client_identifier(request, tier)
        key = f"{tier.value}:{client_id}"

        is_allowed, remaining, retry_after, reset_timestamp = await self.is_allowed_async(
            key, max_requests, window_seconds
        )

        headers = {
            "X-RateLimit-Limit": max_requests,
            "X-RateLimit-Remaining": max(0, remaining),
            "X-RateLimit-Reset": reset_timestamp,
        }

        if not is_allowed:
            headers["Retry-After"] = retry_after

        return is_allowed, headers, retry_after


class RateLimitMiddleware:
    """Pure ASGI middleware to enforce rate limits on all requests"""

    def __init__(
        self,
        app: ASGIApp,
        rate_limiter: Optional[RateLimiter] = None,
        exempt_paths: Optional[list] = None
    ):
        self.app = app
        self.rate_limiter = rate_limiter or RateLimiter()
        self.exempt_paths = exempt_paths or [
            "/health",
            "/api/v1/health",
            "/docs",
            "/openapi.json",
            "/redoc",
        ]

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        if any(path.startswith(exempt) for exempt in self.exempt_paths):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive, send)

        if isinstance(self.rate_limiter, RedisRateLimiter):
            is_allowed, headers, retry_after = await self.rate_limiter.check_rate_limit_async(request)
        else:
            is_allowed, headers, retry_after = self.rate_limiter.check_rate_limit(request)

        if not is_allowed:
            tier = self.rate_limiter._get_tier_for_path(path)
            logger.warning(f"Rate limit exceeded for {path} - Client: {self.rate_limiter._get_client_identifier(request, tier)}")

            response = Response(
                content=json.dumps({
                    "detail": f"Rate limit exceeded. Try again in {retry_after} seconds."
                }),
                status_code=429,
                media_type="application/json",
            )
            for header_name, header_value in headers.items():
                response.headers[header_name] = str(header_value)
            await response(scope, receive, send)
            return

        original_headers = headers

        async def send_with_rate_limit_headers(message):
            if message["type"] == "http.response.start":
                existing_headers = list(message.get("headers", []))
                for h_name, h_value in original_headers.items():
                    existing_headers.append(
                        (h_name.encode(), str(h_value).encode())
                    )
                message["headers"] = existing_headers
            await send(message)

        await self.app(scope, receive, send_with_rate_limit_headers)


_rate_limiter: Optional[Union[RateLimiter, RedisRateLimiter]] = None


def get_rate_limiter() -> Union[RateLimiter, RedisRateLimiter]:
    global _rate_limiter
    if _rate_limiter is None:
        if _is_rate_limit_redis_enabled():
            redis_url = _get_redis_url()
            if redis_url:
                _rate_limiter = RedisRateLimiter(redis_url)
                logger.info(f"Rate limiter initialized with Redis backend (RATE_LIMIT_USE_REDIS=true)")
            else:
                _rate_limiter = RateLimiter()
                logger.warning("RATE_LIMIT_USE_REDIS=true but REDIS_URL not configured. Using in-memory rate limiter.")
        else:
            _rate_limiter = RateLimiter()
            logger.info("Rate limiter initialized with InMemory backend (RATE_LIMIT_USE_REDIS=false)")
    return _rate_limiter


def rate_limit(max_requests: int = 10, window_seconds: int = 3600):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            request: Optional[Request] = None

            for key, value in kwargs.items():
                if isinstance(value, Request):
                    request = value
                    break

            if request is None:
                for arg in args:
                    if isinstance(arg, Request):
                        request = arg
                        break

            if request is None:
                return await func(*args, **kwargs)

            limiter = get_rate_limiter()
            client_ip = limiter._get_client_ip(request)
            endpoint = request.url.path
            key = f"decorator:{client_ip}:{endpoint}"

            is_allowed, remaining, retry_after, reset_timestamp = limiter.is_allowed(
                key, max_requests, window_seconds
            )

            if not is_allowed:
                logger.warning(f"Rate limit exceeded for {key}")
                raise RateLimitExceeded(
                    detail=f"Rate limit exceeded. Try again in {retry_after} seconds.",
                    retry_after=retry_after
                )

            return await func(*args, **kwargs)

        return wrapper
    return decorator


def get_rate_limit_key(customer_id: str, endpoint: str) -> str:
    return f"customer:{customer_id}:{endpoint}"
