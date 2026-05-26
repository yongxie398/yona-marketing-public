"""
Detailed Profiling Middleware
Traces exactly where time is spent in the request lifecycle
"""

import time
import logging
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger(__name__)


class ProfilingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that adds detailed timing logs for each request
    to identify where time is being spent
    """
    
    def __init__(self, app: ASGIApp):
        super().__init__(app)
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip profiling for certain paths
        path = request.url.path
        if path in ['/docs', '/openapi.json', '/redoc', '/health']:
            return await call_next(request)
        
        start_time = time.perf_counter()
        
        # Log request start
        logger.info(f"[PROFILING] Request started: {request.method} {path}")
        
        try:
            response = await call_next(request)
            
            total_time = (time.perf_counter() - start_time) * 1000
            
            # Log detailed timing
            logger.info(
                f"[PROFILING] Request completed: {request.method} {path} "
                f"- Total: {total_time:.2f}ms "
                f"- Status: {response.status_code}"
            )
            
            # Add profiling header to response
            response.headers["X-Total-Time"] = f"{total_time:.2f}ms"
            
            return response
            
        except Exception as e:
            total_time = (time.perf_counter() - start_time) * 1000
            logger.error(
                f"[PROFILING] Request failed: {request.method} {path} "
                f"- Total: {total_time:.2f}ms "
                f"- Error: {e}"
            )
            raise
