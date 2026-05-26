"""Performance Monitoring Utilities

This module provides decorators and utilities for monitoring API endpoint
and database query performance.
"""

import time
import logging
import functools
from typing import Optional, Callable, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class PerformanceMonitor:
    """Monitor and log performance metrics for endpoints and queries."""
    
    # Thresholds for slow query warnings (in seconds)
    SLOW_QUERY_THRESHOLD = 1.0
    VERY_SLOW_QUERY_THRESHOLD = 3.0
    
    @staticmethod
    def monitor_endpoint(endpoint_name: Optional[str] = None):
        """Decorator to monitor API endpoint performance.
        
        Usage:
            @router.get("/dashboard")
            @PerformanceMonitor.monitor_endpoint("billing_dashboard")
            async def get_dashboard():
                ...
        """
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                name = endpoint_name or func.__name__
                start_time = time.time()
                
                try:
                    result = await func(*args, **kwargs)
                    duration = time.time() - start_time
                    
                    PerformanceMonitor._log_performance(name, duration)
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(
                        f"Endpoint {name} failed after {duration:.3f}s: {e}"
                    )
                    raise
            
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                name = endpoint_name or func.__name__
                start_time = time.time()
                
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start_time
                    
                    PerformanceMonitor._log_performance(name, duration)
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(
                        f"Endpoint {name} failed after {duration:.3f}s: {e}"
                    )
                    raise
            
            return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
        return decorator
    
    @staticmethod
    def monitor_query(query_name: Optional[str] = None):
        """Decorator to monitor database query performance.
        
        Usage:
            @PerformanceMonitor.monitor_query("get_monthly_revenue")
            async def get_monthly_revenue(store_id):
                ...
        """
        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                name = query_name or func.__name__
                start_time = time.time()
                
                try:
                    result = await func(*args, **kwargs)
                    duration = time.time() - start_time
                    
                    PerformanceMonitor._log_query_performance(name, duration)
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(
                        f"Query {name} failed after {duration:.3f}s: {e}"
                    )
                    raise
            
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                name = query_name or func.__name__
                start_time = time.time()
                
                try:
                    result = func(*args, **kwargs)
                    duration = time.time() - start_time
                    
                    PerformanceMonitor._log_query_performance(name, duration)
                    return result
                except Exception as e:
                    duration = time.time() - start_time
                    logger.error(
                        f"Query {name} failed after {duration:.3f}s: {e}"
                    )
                    raise
            
            return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
        return decorator
    
    @staticmethod
    def _log_performance(endpoint_name: str, duration: float):
        """Log endpoint performance metrics."""
        if duration >= PerformanceMonitor.VERY_SLOW_QUERY_THRESHOLD:
            logger.warning(
                f"🐌 VERY SLOW ENDPOINT: {endpoint_name} took {duration:.3f}s "
                f"(threshold: {PerformanceMonitor.VERY_SLOW_QUERY_THRESHOLD}s)"
            )
        elif duration >= PerformanceMonitor.SLOW_QUERY_THRESHOLD:
            logger.warning(
                f"⚠️  SLOW ENDPOINT: {endpoint_name} took {duration:.3f}s "
                f"(threshold: {PerformanceMonitor.SLOW_QUERY_THRESHOLD}s)"
            )
        else:
            logger.debug(f"✅ Endpoint {endpoint_name} completed in {duration:.3f}s")
    
    @staticmethod
    def _log_query_performance(query_name: str, duration: float):
        """Log query performance metrics."""
        if duration >= PerformanceMonitor.VERY_SLOW_QUERY_THRESHOLD:
            logger.warning(
                f"🐌 VERY SLOW QUERY: {query_name} took {duration:.3f}s "
                f"(threshold: {PerformanceMonitor.VERY_SLOW_QUERY_THRESHOLD}s)"
            )
        elif duration >= PerformanceMonitor.SLOW_QUERY_THRESHOLD:
            logger.warning(
                f"⚠️  SLOW QUERY: {query_name} took {duration:.3f}s "
                f"(threshold: {PerformanceMonitor.SLOW_QUERY_THRESHOLD}s)"
            )
        else:
            logger.debug(f"✅ Query {query_name} completed in {duration:.3f}s")


class QueryTimer:
    """Context manager for timing database queries.
    
    Usage:
        with QueryTimer("get_billing_events") as timer:
            result = session.query(BillingEvent).all()
        print(f"Query took {timer.duration:.3f}s")
    """
    
    def __init__(self, query_name: str, log_threshold: float = 1.0):
        self.query_name = query_name
        self.log_threshold = log_threshold
        self.start_time: Optional[float] = None
        self.duration: Optional[float] = None
    
    def __enter__(self):
        self.start_time = time.time()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration = time.time() - self.start_time
        
        if exc_type is not None:
            logger.error(
                f"Query {self.query_name} failed after {self.duration:.3f}s: {exc_val}"
            )
        elif self.duration >= self.log_threshold:
            logger.warning(
                f"SLOW QUERY: {self.query_name} took {self.duration:.3f}s"
            )
        else:
            logger.debug(f"Query {self.query_name} completed in {self.duration:.3f}s")
        
        return False  # Don't suppress exceptions


# Import asyncio here to avoid circular imports
import asyncio


# Convenience function for quick timing
def timed(name: Optional[str] = None):
    """Quick decorator for timing functions.
    
    Usage:
        @timed("my_function")
        def my_function():
            ...
    """
    return PerformanceMonitor.monitor_endpoint(name)
