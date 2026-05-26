from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Scope, Receive, Send
from datetime import datetime, timezone
import logging
import os
import traceback
from app.api.api_v1.api import api_router
from app.api.v1.endpoints.tracking import router as tracking_router
from app.api.v1.endpoints.attribution import router as attribution_router
from app.core.config import settings
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.backends.redis import RedisBackend
from redis import asyncio as aioredis

from app.core.rate_limiter import RateLimitMiddleware, RateLimitExceeded, get_rate_limiter

from app.core.csrf import CSRFMiddleware, CSRFError
from app.core.exceptions import TokenExpiredError
from app.core.threat_detector import get_threat_detector
from app.middleware.ip_ban_middleware import IPBanMiddleware, get_ban_store
from app.middleware.validation_middleware import ValidationMiddleware


class SecurityHeadersMiddleware:
    """Pure ASGI middleware to add comprehensive security headers to all responses."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                security_headers = [
                    (b"Strict-Transport-Security", b"max-age=31536000; includeSubDomains"),
                    (b"X-Content-Type-Options", b"nosniff"),
                    (b"X-XSS-Protection", b"1; mode=block"),
                    (b"Referrer-Policy", b"strict-origin-when-cross-origin"),
                    (b"Content-Security-Policy",
                     b"default-src 'self'; "
                     b"script-src 'self' 'unsafe-inline' https://cdn.shopify.com; "
                     b"style-src 'self' 'unsafe-inline'; "
                     b"img-src 'self' data: https:; "
                     b"font-src 'self'; "
                     b"connect-src 'self' https://*.shopify.com " + settings.BASE_URL.encode() + b"; "
                     b"frame-ancestors 'self' https://*.shopify.com https://*.myshopify.com https://admin.shopify.com;"),
                    (b"Permissions-Policy", b"geolocation=(), microphone=(), camera=()"),
                ]
                headers.extend(security_headers)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_security_headers)

# Set up logging
_log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
logging.basicConfig(
    level=getattr(logging, _log_level, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if settings.ENVIRONMENT != "production" else None,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
)

# Set all CORS enabled origins
# Never use wildcard (*) with credentials - security best practice
# Origins are configurable via BACKEND_CORS_ORIGINS environment variable

def get_cors_origins() -> list[str]:
    """Get CORS origins based on environment and configuration."""
    # Use configured origins if provided
    if settings.cors_origins:
        origins = [str(origin) for origin in settings.cors_origins if origin != "*"]
        if origins:
            return origins
    
    # Default origins based on environment
    if settings.ENVIRONMENT == "development":
        return [
            "http://localhost:3000",
            "http://localhost:3001",
            settings.FRONTEND_URL,
        ]
    else:
        return [
            settings.FRONTEND_URL,
        ]

cors_origins = get_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*", "X-CSRF-Token"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset", "X-CSRF-Token"],
    max_age=600,  # Cache preflight requests for 10 minutes
)

logger.info(f"CORS configured with {len(cors_origins)} allowed origins: {cors_origins}")

logger.info(f"[URL CONFIG] ENVIRONMENT={settings.ENVIRONMENT}")
logger.info(f"[URL CONFIG] BASE_URL={settings.BASE_URL}")
logger.info(f"[URL CONFIG] FRONTEND_URL={settings.FRONTEND_URL}")
logger.info(f"[URL CONFIG] SHOPIFY_APP_HANDLE={settings.SHOPIFY_APP_HANDLE}")
if settings.ENVIRONMENT == "production":
    if "-dev" in settings.BASE_URL:
        logger.error("[URL CONFIG] CRITICAL: BASE_URL contains '-dev' in production! This will cause billing callback redirects to dev environment.")
    if "-dev" in settings.FRONTEND_URL:
        logger.error("[URL CONFIG] CRITICAL: FRONTEND_URL contains '-dev' in production! This will cause auth redirects to dev environment.")

# Add security headers middleware
# This should be added early to ensure headers are set on all responses
app.add_middleware(SecurityHeadersMiddleware)
logger.info("Security headers middleware initialized")

app.add_middleware(
    RateLimitMiddleware,
    rate_limiter=get_rate_limiter(),
    exempt_paths=[
        "/health",
        "/api/v1/health",
        "/api/v1/system/health",
        "/api/v1/system/health/detailed",
        "/api/v1/system/health/redis",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/api/v1/billing/webhooks",
    ]
)
logger.info("Rate limiting middleware initialized")

app.add_middleware(
    ValidationMiddleware,
    max_body_size=1024 * 1024,
    log_validation_failures=True,
    block_on_sql_injection=True,
)
logger.info("Input validation middleware initialized")

app.add_middleware(
    IPBanMiddleware,
    ban_store=get_ban_store(),
    exempt_paths=[
        "/health",
        "/api/v1/health",
        "/api/v1/system/health",
    ],
    auto_ban_enabled=True,
)
logger.info("IP ban middleware initialized (with threat detection integration)")

# Add CSRF protection middleware
# This should be added after CORS but before rate limiting to ensure CSRF cookie is set
# 
# CSRF EXEMPTION RULES:
# - Webhooks: Exempt (called by external services, not browsers)
# - Tracking: Exempt (tracking pixels, no cookies)
# - Health checks: Exempt (monitoring tools)
# - API key auth endpoints: Exempt (service-to-service, not browser-based)
# - Custom-header auth: Auto-exempted via trusted_auth_headers (inherently CSRF-safe)
#   Browsers cannot send custom headers cross-origin, so requests with
#   X-Shopify-Session-Token or X-API-Key are already protected against CSRF.
#
csrf_exempt_paths = {
    # External service webhooks (no browser/cookies involved)
    "/api/v1/webhooks",       # Webhooks from Shopify and other external services
    "/api/v1/tracking",       # Tracking pixels (no cookies)
    "/api/v1/health",         # Health check endpoint (monitoring tools)
    
    # Service-to-service API endpoints (API key authentication, no browser involvement)
    "/api/v1/shops",          # Shop operations (API key auth, OAuth callback only)
    "/api/v1/stores",         # Store operations (called server-to-server by Next.js API routes)
    "/api/v1/events",         # Event operations (API key auth)
    "/api/v1/messages",       # Message operations (API key auth)
    "/api/v1/ai",             # AI operations (API key auth)
    "/api/v1/attribution",    # Attribution operations (API key auth)
    "/api/v1/gdpr",           # GDPR operations (API key auth)
    
    # Public read-only billing endpoints (no state changes)
    "/api/v1/billing/plans",  # Public plan listing (GET only)
    
    # Billing webhooks (HMAC verified, not CSRF - server-to-server from Shopify)
    "/api/v1/billing/webhooks",  # Shopify billing webhooks
    
    # Public customer-facing endpoints (JWT token in body, inherently CSRF-safe)
    "/api/v1/unsubscribe",    # Unsubscribe operations (token auth in request body)
    "/api/v1/resubscribe",    # Resubscribe operations (token auth in request body)
    
    # Security admin endpoints (admin API key auth, not browser-based)
    "/api/v1/security",       # IP ban & threat detection management (admin API key auth)
}
app.add_middleware(
    CSRFMiddleware,
    exempt_paths=csrf_exempt_paths,
    trusted_auth_headers={
        "X-Shopify-Session-Token",
        "X-API-Key",
    },
    cookie_secure=settings.ENVIRONMENT == "production",
    cookie_httponly=True,
    cookie_samesite="Lax",
)
logger.info("CSRF protection middleware initialized")

# Add performance monitoring middleware
# This tracks API response times and endpoint statistics
from app.core.performance_monitor import PerformanceMonitoringMiddleware
app.add_middleware(PerformanceMonitoringMiddleware)
logger.info("Performance monitoring middleware initialized")

# Add GZip compression middleware
# Compresses responses larger than 1000 bytes
app.add_middleware(GZipMiddleware, minimum_size=1000)
logger.info("GZip compression middleware initialized")

# CSRF error exception handler
@app.exception_handler(CSRFError)
async def csrf_exception_handler(request: Request, exc: CSRFError):
    """Handle CSRF validation errors (HTTP 403)"""
    logger.warning(f"CSRF error for {request.url.path} - IP: {request.client.host if request.client else 'unknown'}")
    
    return JSONResponse(
        status_code=403,
        content={
            "detail": "CSRF validation failed",
            "message": exc.message
        }
    )

# Rate limit exceeded exception handler
@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
    """Handle rate limit exceeded exceptions (HTTP 429)"""
    logger.warning(f"Rate limit exceeded for {request.url.path} - IP: {request.client.host if request.client else 'unknown'}")
    
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(exc.retry_after)},
        content={
            "detail": exc.detail,
            "message": "Too many requests. Please slow down and try again later.",
            "retry_after": exc.retry_after
        }
    )

@app.exception_handler(ClientDisconnect)
async def client_disconnect_handler(request: Request, exc: ClientDisconnect):
    logger.warning(f"Client disconnected during request: {request.method} {request.url.path}")
    return JSONResponse(
        status_code=204,
        content={"detail": "Client disconnected", "message": "The client closed the connection before the response was sent."}
    )

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle all unhandled exceptions"""
    logger.error(f"Unhandled exception: {exc}")
    logger.debug(f"Traceback: {traceback.format_exc()}")
    
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "message": "An unexpected error occurred. Please try again later."
        }
    )

# Validation exception handler
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle validation errors"""
    serializable_errors = []
    for error in exc.errors():
        error_copy = {k: v for k, v in error.items() if k != 'ctx'}
        if 'ctx' in error:
            error_copy['ctx'] = {k: str(v) for k, v in error['ctx'].items()}
        serializable_errors.append(error_copy)
    
    logger.warning(f"Validation error: {serializable_errors}")
    
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation error",
            "errors": serializable_errors,
            "message": "Invalid request parameters. Please check your input and try again."
        }
    )

# HTTP exception handler
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        client_host = request.client.host if request.client else "unknown"
        logger.info(
            f"HTTP error {exc.status_code}: {exc.detail} - "
            f"{request.method} {request.url.path} from {client_host}"
        )
    else:
        logger.info(f"HTTP error {exc.status_code}: {exc.detail} - {request.method} {request.url.path}")
    
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "message": exc.detail
        }
    )

@app.exception_handler(TokenExpiredError)
async def token_expired_exception_handler(request: Request, exc: TokenExpiredError):
    """Handle Shopify token expiry - return structured 401 with reauth URL."""
    logger.warning(
        f"Token expired for store {exc.store_id} ({exc.shop_domain}): {exc.reason}"
    )
    return JSONResponse(
        status_code=401,
        content={
            "detail": "Shopify access token expired",
            "needs_reauth": True,
            "reauth_url": exc.reauth_url,
            "store_id": str(exc.store_id),
            "shop_domain": exc.shop_domain,
            "reason": exc.reason,
        },
    )

app.include_router(api_router, prefix=settings.API_V1_STR)

app.include_router(tracking_router, tags=["tracking"])

app.include_router(attribution_router, prefix=settings.API_V1_STR + "/attribution", tags=["attribution"])

# Health check endpoint for Railway
@app.get("/api/v1/health")
async def health_check():
    """Health check endpoint for Railway deployment"""
    return {
        "status": "healthy",
        "service": "yona-marketing-api",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

# Start campaign scheduler on startup (if not in standalone mode)
@app.on_event("startup")
async def startup_event():
    """Start background services on application startup"""
    logger.info("Starting AI Revenue Agent services...")
    
    # Test database connection at startup
    try:
        from app.db import engine, log_pool_status
        from sqlalchemy import text
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
            logger.info("[DB STARTUP] Database connection test: SUCCESS")
        log_pool_status()
    except Exception as e:
        logger.error(f"[DB STARTUP] Database connection test: FAILED - {e}")
        logger.error(f"[DB STARTUP] DB_CONNECTION_MODE={settings.DB_CONNECTION_MODE}")
        logger.error(f"[DB STARTUP] SUPABASE_DB_USER={settings.SUPABASE_DB_USER}")
        logger.error(f"[DB STARTUP] SUPABASE_DB_HOST={settings.SUPABASE_DB_HOST}")
        logger.error(f"[DB STARTUP] SUPABASE_DB_PORT={settings.SUPABASE_DB_PORT}")
        try:
            from app.db import dispose_pool
            dispose_pool()
            logger.info("[DB STARTUP] Disposed pool, retrying connection...")
            with engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                result.fetchone()
                logger.info("[DB STARTUP] Database connection test after pool dispose: SUCCESS")
        except Exception as e2:
            logger.error(f"[DB STARTUP] Database connection still failing after pool dispose: {e2}")
    
    # Initialize FastAPI Cache with configurable backend
    # Use Redis if CACHE_USE_REDIS=True and REDIS_URL is configured, otherwise InMemory
    try:
        if settings.CACHE_USE_REDIS and settings.REDIS_URL:
            from app.core.redis import get_async_redis
            redis = get_async_redis()
            if redis is None:
                redis = aioredis.from_url(settings.REDIS_URL, encoding="utf8", decode_responses=True, max_connections=3)
            FastAPICache.init(RedisBackend(redis), prefix="fastapi-cache")
            logger.info(f"FastAPI Cache initialized with Redis backend (CACHE_USE_REDIS=true)")
        else:
            FastAPICache.init(InMemoryBackend(), prefix="fastapi-cache")
            reason = "CACHE_USE_REDIS=false" if not settings.CACHE_USE_REDIS else "REDIS_URL not configured"
            logger.warning(f"FastAPI Cache initialized with InMemory backend ({reason}) — cache NOT shared across workers, expect higher latency on cached endpoints")
    except Exception as e:
        logger.warning(f"Failed to initialize FastAPI Cache with Redis: {e}. Falling back to InMemory backend.")
        try:
            FastAPICache.init(InMemoryBackend(), prefix="fastapi-cache")
            logger.warning("FastAPI Cache initialized with InMemory backend (Redis fallback) — cache NOT shared across workers")
        except Exception as e2:
            logger.warning(f"Failed to initialize FastAPI Cache: {e2}. Caching disabled.")
    
    # Initialize shared Redis pools BEFORE other services
    try:
        from app.core.redis import get_async_redis, get_sync_redis
        async_pool = get_async_redis()
        sync_pool = get_sync_redis()
        if async_pool:
            logger.info("Shared async Redis pool initialized at startup")
        if sync_pool:
            logger.info("Shared sync Redis pool initialized at startup")
    except Exception as e:
        logger.warning(f"Failed to initialize shared Redis pools: {e}")

    # Initialize rate limiter
    try:
        rate_limiter = get_rate_limiter()
    except Exception as e:
        logger.warning(f"Failed to initialize rate limiter: {e}")

    # Log Redis health at startup
    try:
        from app.core.redis import check_redis_health
        redis_health = await check_redis_health()
        logger.info(f"Redis health at startup: {redis_health}")

        async_info = redis_health.get("async", {})
        connected = async_info.get("connected_clients", 0)
        max_clients = async_info.get("max_clients", 0)
        if max_clients > 0 and connected > max_clients * 0.7:
            logger.warning(
                f"Redis connections near limit: {connected}/{max_clients} "
                f"({connected/max_clients*100:.0f}%). Consider upgrading Redis Cloud plan."
            )
    except Exception as e:
        logger.warning(f"Failed to check Redis health at startup: {e}")
    
    # Start campaign scheduler only if not in standalone mode
    if not settings.SCHEDULER_STANDALONE_MODE:
        from app.services.campaign_scheduler import campaign_scheduler
        from app.services.subscription_sync_scheduler import subscription_sync_scheduler
        import asyncio
        
        # Run schedulers in background
        asyncio.create_task(campaign_scheduler.start())
        logger.info("Campaign scheduler started (embedded mode)")
        
        # Start subscription sync scheduler
        asyncio.create_task(subscription_sync_scheduler.start())
        logger.info("Subscription sync scheduler started (embedded mode)")
    else:
        logger.info("Campaign scheduler running in standalone mode - skipping embedded scheduler")

@app.on_event("shutdown")
async def shutdown_event():
    """Stop background services on application shutdown"""
    logger.info("Shutting down AI Revenue Agent services...")

    try:
        from app.core.redis import close_redis_pools
        await close_redis_pools()
    except Exception as e:
        logger.warning(f"Error closing Redis pools during shutdown: {e}")

    # Stop campaign scheduler only if not in standalone mode
    if not settings.SCHEDULER_STANDALONE_MODE:
        from app.services.campaign_scheduler import campaign_scheduler
        from app.services.subscription_sync_scheduler import subscription_sync_scheduler
        
        await campaign_scheduler.stop()
        logger.info("Campaign scheduler stopped")
        
        await subscription_sync_scheduler.stop()
        logger.info("Subscription sync scheduler stopped")
