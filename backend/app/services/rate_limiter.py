# Rate Limiter Service
# Handles rate limiting and throttling for message delivery

import time
import redis
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

class RateLimiter:
    MAX_MEMORY_STORE_SIZE = 10000

    def __init__(self, redis_client=None):
        """Initialize rate limiter with Redis or in-memory storage"""
        self.redis = redis_client
        self.memory_store = {}
        self.is_enabled = True
        
        # Default rate limits (can be overridden by store configuration)
        self.default_limits = {
            # Store-level limits (increased for testing)
            "store": {
                "hourly": 1000,   # Messages per hour per store (was 100)
                "daily": 10000    # Messages per day per store (was 1000)
            },
            # Provider-level limits (e.g., SendGrid)
            "provider": {
                "sendgrid": {
                    "hourly": 5000,  # Messages per hour
                    "daily": 50000   # Messages per day
                }
            },
            # System-wide limits
            "system": {
                "hourly": 10000,  # Messages per hour
                "daily": 100000   # Messages per day
            }
        }
    
    def is_allowed(self, key_type: str, key: str, limit_type: str = "hourly") -> bool:
        """Check if a key is allowed to send messages based on rate limits"""
        if not self.is_enabled:
            return True
        
        # Get the appropriate limit based on key type, key, and limit type
        limit = self._get_limit(key_type, key, limit_type)
        if limit is None:
            return True
        
        # Check rate limit using Redis or memory
        if self.redis:
            return self._check_redis_limit(key_type, key, limit, limit_type)
        else:
            return self._check_memory_limit(key_type, key, limit, limit_type)
    
    def _get_limit(self, key_type: str, key: str, limit_type: str) -> Optional[int]:
        """Get the rate limit for a specific key type, key, and limit type"""
        if key_type == "provider":
            # For provider limits, extract provider name from key (format: provider:sendgrid)
            try:
                provider = key.split(":")[1]
                return self.default_limits.get(key_type, {}).get(provider, {}).get(limit_type)
            except IndexError:
                return None
        else:
            return self.default_limits.get(key_type, {}).get(limit_type)
    
    def _check_redis_limit(self, key_type: str, key: str, limit: int, limit_type: str) -> bool:
        """Check rate limit using Redis"""
        try:
            # Create a Redis key with the format: rate_limit:{key_type}:{key}:{limit_type}
            redis_key = f"rate_limit:{key_type}:{key}:{limit_type}"
            
            # Set TTL based on limit type
            ttl = 3600 if limit_type == "hourly" else 86400
            
            # Get current count
            current = self.redis.incr(redis_key)
            
            # Set TTL if this is the first request
            if current == 1:
                self.redis.expire(redis_key, ttl)
            
            return current <= limit
        except redis.TimeoutError as e:
            # Handle Redis timeout specifically
            logger.warning(f"Redis timeout during rate limit check: {e}. Falling back to memory limiter.")
            # Temporarily disable Redis and use memory fallback
            return self._check_memory_limit(key_type, key, limit, limit_type)
        except Exception as e:
            # Fall back to allowing the request if Redis fails
            logger.error(f"Redis rate limit check failed: {e}. Falling back to memory limiter.")
            return self._check_memory_limit(key_type, key, limit, limit_type)
    
    def _check_memory_limit(self, key_type: str, key: str, limit: int, limit_type: str) -> bool:
        """Check rate limit using in-memory storage"""
        try:
            now = time.time()
            store_key = f"{key_type}:{key}:{limit_type}"
            
            # Clean up old entries
            self._cleanup_memory_store(now)
            
            # Get or create entry
            if store_key not in self.memory_store:
                self.memory_store[store_key] = {
                    "count": 0,
                    "reset_at": now + (3600 if limit_type == "hourly" else 86400)
                }
            
            entry = self.memory_store[store_key]
            
            # Check if reset time has passed
            if now > entry["reset_at"]:
                # Reset the counter
                entry["count"] = 0
                entry["reset_at"] = now + (3600 if limit_type == "hourly" else 86400)
            
            # Check limit
            if entry["count"] >= limit:
                return False
            
            # Increment count
            entry["count"] += 1
            return True
        except Exception as e:
            # Fall back to allowing the request if memory check fails
            logger.error(f"Memory rate limit check failed: {e}")
            return True
    
    def _cleanup_memory_store(self, now: float):
        """Clean up expired entries from memory store"""
        expired_keys = [key for key, entry in self.memory_store.items() if now > entry["reset_at"]]
        for key in expired_keys:
            del self.memory_store[key]

        while len(self.memory_store) > self.MAX_MEMORY_STORE_SIZE:
            oldest_key = next(iter(self.memory_store))
            del self.memory_store[oldest_key]
    
    def get_current_usage(self, key_type: str, key: str, limit_type: str = "hourly") -> Dict[str, Any]:
        """Get current usage statistics for a key"""
        if self.redis:
            return self._get_redis_usage(key_type, key, limit_type)
        else:
            return self._get_memory_usage(key_type, key, limit_type)
    
    def _get_redis_usage(self, key_type: str, key: str, limit_type: str) -> Dict[str, Any]:
        """Get usage statistics from Redis"""
        redis_key = f"rate_limit:{key_type}:{key}:{limit_type}"
        try:
            count = int(self.redis.get(redis_key) or 0)
            ttl = self.redis.ttl(redis_key)
            limit = self._get_limit(key_type, key, limit_type) or 0
            
            return {
                "count": count,
                "limit": limit,
                "remaining": max(0, limit - count),
                "reset_in": ttl if ttl > 0 else (3600 if limit_type == "hourly" else 86400)
            }
        except Exception:
            return {
                "count": 0,
                "limit": 0,
                "remaining": 0,
                "reset_in": 0
            }
    
    def _get_memory_usage(self, key_type: str, key: str, limit_type: str) -> Dict[str, Any]:
        """Get usage statistics from memory"""
        now = time.time()
        store_key = f"{key_type}:{key}:{limit_type}"
        entry = self.memory_store.get(store_key, {})
        
        count = entry.get("count", 0)
        reset_at = entry.get("reset_at", now + (3600 if limit_type == "hourly" else 86400))
        limit = self._get_limit(key_type, key, limit_type) or 0
        
        return {
            "count": count,
            "limit": limit,
            "remaining": max(0, limit - count),
            "reset_in": max(0, int(reset_at - now))
        }
    
    def update_limit(self, key_type: str, limit_type: str, value: int):
        """Update the default rate limit for a specific type"""
        if key_type in self.default_limits:
            self.default_limits[key_type][limit_type] = value
    
    def disable(self):
        """Disable rate limiting"""
        self.is_enabled = False
    
    def enable(self):
        """Enable rate limiting"""
        self.is_enabled = True

def create_redis_client():
    """Create a Redis client configured for Redis Cloud with local fallback"""
    from app.core.config import settings

    try:
        from app.core.redis import get_sync_redis
        shared = get_sync_redis()
        if shared:
            print("Using shared Redis connection pool")
            return shared
    except Exception:
        pass

    redis_host = settings.REDIS_CLOUD_HOST
    redis_port = settings.REDIS_CLOUD_PORT or 17925
    redis_username = settings.REDIS_CLOUD_USERNAME or 'default'
    redis_password = settings.REDIS_CLOUD_PASSWORD

    if redis_host and redis_password:
        print("Using Redis Cloud configuration")
        redis_client = redis.Redis(
            host=redis_host,
            port=redis_port,
            username=redis_username,
            password=redis_password,
            ssl=False,
            db=0,
            decode_responses=True,
            socket_timeout=5,
            socket_connect_timeout=5,
            retry_on_timeout=True,
            max_connections=3
        )
    else:
        print("Using local Redis configuration (fallback)")
        import urllib.parse
        redis_url = settings.REDIS_URL
        redis_password = settings.REDIS_PASSWORD

        parsed_url = urllib.parse.urlparse(redis_url)
        host = parsed_url.hostname or 'localhost'
        port = parsed_url.port or 6379

        redis_client = redis.Redis(
            host=host,
            port=port,
            password=redis_password,
            username=getattr(settings, 'REDIS_USERNAME', None),
            decode_responses=True,
            socket_timeout=5,
            socket_connect_timeout=5,
            retry_on_timeout=True,
            max_connections=3
        )

    return redis_client


_rate_limiter_instance = None


def get_service_rate_limiter():
    global _rate_limiter_instance
    if _rate_limiter_instance is None:
        try:
            redis_client = create_redis_client()
            _rate_limiter_instance = RateLimiter(redis_client=redis_client)
        except Exception as e:
            print(f"Failed to connect to Redis Cloud: {e}")
            print("Falling back to memory-based rate limiting")
            _rate_limiter_instance = RateLimiter(redis_client=None)
    return _rate_limiter_instance


rate_limiter = get_service_rate_limiter()