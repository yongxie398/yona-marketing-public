"""
Performance Monitoring Middleware

Tracks API response times, database query performance, and system metrics.
Provides endpoints for monitoring dashboard and alerting.
"""

import time
import logging
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from collections import defaultdict
import statistics

from fastapi import Request, Response
from starlette.types import ASGIApp, Scope, Receive, Send

logger = logging.getLogger(__name__)


@dataclass
class RequestMetrics:
    """Metrics for a single request"""
    path: str
    method: str
    status_code: int
    duration_ms: float
    timestamp: datetime
    user_agent: Optional[str] = None
    store_id: Optional[str] = None


@dataclass
class EndpointStats:
    """Statistics for an endpoint"""
    path: str
    method: str
    request_count: int = 0
    total_duration_ms: float = 0.0
    min_duration_ms: float = float('inf')
    max_duration_ms: float = 0.0
    durations: List[float] = field(default_factory=list)
    error_count: int = 0
    last_request_at: Optional[datetime] = None

    def add_request(self, duration_ms: float, status_code: int):
        """Add a request to the statistics"""
        self.request_count += 1
        self.total_duration_ms += duration_ms
        self.min_duration_ms = min(self.min_duration_ms, duration_ms)
        self.max_duration_ms = max(self.max_duration_ms, duration_ms)
        self.durations.append(duration_ms)
        self.last_request_at = datetime.now(timezone.utc)

        if status_code >= 400:
            self.error_count += 1

        # Keep only last 1000 durations for memory efficiency
        if len(self.durations) > 1000:
            self.durations = self.durations[-1000:]

    @property
    def avg_duration_ms(self) -> float:
        """Calculate average duration"""
        if self.request_count == 0:
            return 0.0
        return self.total_duration_ms / self.request_count

    @property
    def p50_duration_ms(self) -> float:
        """Calculate 50th percentile (median) duration"""
        if not self.durations:
            return 0.0
        return statistics.median(self.durations)

    @property
    def p95_duration_ms(self) -> float:
        """Calculate 95th percentile duration"""
        if not self.durations:
            return 0.0
        sorted_durations = sorted(self.durations)
        index = int(len(sorted_durations) * 0.95)
        return sorted_durations[min(index, len(sorted_durations) - 1)]

    @property
    def p99_duration_ms(self) -> float:
        """Calculate 99th percentile duration"""
        if not self.durations:
            return 0.0
        sorted_durations = sorted(self.durations)
        index = int(len(sorted_durations) * 0.99)
        return sorted_durations[min(index, len(sorted_durations) - 1)]

    @property
    def error_rate(self) -> float:
        """Calculate error rate"""
        if self.request_count == 0:
            return 0.0
        return self.error_count / self.request_count

    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            "path": self.path,
            "method": self.method,
            "request_count": self.request_count,
            "avg_duration_ms": round(self.avg_duration_ms, 2),
            "min_duration_ms": round(self.min_duration_ms, 2) if self.min_duration_ms != float('inf') else 0,
            "max_duration_ms": round(self.max_duration_ms, 2),
            "p50_duration_ms": round(self.p50_duration_ms, 2),
            "p95_duration_ms": round(self.p95_duration_ms, 2),
            "p99_duration_ms": round(self.p99_duration_ms, 2),
            "error_count": self.error_count,
            "error_rate": round(self.error_rate * 100, 2),
            "last_request_at": self.last_request_at.isoformat() if self.last_request_at else None,
        }


class PerformanceMonitor:
    """
    Performance monitoring system for tracking API metrics.

    Features:
    - Request/response timing
    - Endpoint-level statistics
    - Error rate tracking
    - Percentile calculations (p50, p95, p99)
    - Slow query detection
    """

    def __init__(self):
        self.endpoint_stats: Dict[str, EndpointStats] = defaultdict(
            lambda: EndpointStats(path="", method="")
        )
        self.recent_requests: List[RequestMetrics] = []
        self.max_recent_requests = 10000
        self.slow_request_threshold_ms = 500

    def record_request(
        self,
        path: str,
        method: str,
        status_code: int,
        duration_ms: float,
        user_agent: Optional[str] = None,
        store_id: Optional[str] = None
    ):
        """Record a request metric"""
        # Create metric
        metric = RequestMetrics(
            path=path,
            method=method,
            status_code=status_code,
            duration_ms=duration_ms,
            timestamp=datetime.now(timezone.utc),
            user_agent=user_agent,
            store_id=store_id
        )

        # Add to recent requests
        self.recent_requests.append(metric)
        if len(self.recent_requests) > self.max_recent_requests:
            self.recent_requests = self.recent_requests[-self.max_recent_requests:]

        # Update endpoint stats
        key = f"{method}:{path}"
        if key not in self.endpoint_stats or not self.endpoint_stats[key].path:
            self.endpoint_stats[key] = EndpointStats(path=path, method=method)
        self.endpoint_stats[key].add_request(duration_ms, status_code)

        # Log slow requests
        if duration_ms > self.slow_request_threshold_ms:
            logger.warning(
                f"Slow request detected: {method} {path} took {duration_ms:.2f}ms "
                f"(status: {status_code})"
            )

    def get_endpoint_stats(self, path: Optional[str] = None) -> Dict:
        """Get statistics for all endpoints or a specific endpoint"""
        if path:
            key = path
            if key in self.endpoint_stats:
                return self.endpoint_stats[key].to_dict()
            return {}

        return {
            key: stats.to_dict()
            for key, stats in self.endpoint_stats.items()
        }

    def get_slow_endpoints(self, threshold_ms: float = 500) -> List[Dict]:
        """Get endpoints with average response time above threshold"""
        slow = []
        for key, stats in self.endpoint_stats.items():
            if stats.avg_duration_ms > threshold_ms:
                slow.append(stats.to_dict())
        return sorted(slow, key=lambda x: x["avg_duration_ms"], reverse=True)

    def get_error_prone_endpoints(self, min_requests: int = 10) -> List[Dict]:
        """Get endpoints with high error rates"""
        error_prone = []
        for key, stats in self.endpoint_stats.items():
            if stats.request_count >= min_requests and stats.error_rate > 0.05:  # > 5% error rate
                error_prone.append(stats.to_dict())
        return sorted(error_prone, key=lambda x: x["error_rate"], reverse=True)

    def get_recent_requests(
        self,
        path: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        limit: int = 100
    ) -> List[Dict]:
        """Get recent requests with optional filtering"""
        filtered = self.recent_requests

        if path:
            filtered = [r for r in filtered if r.path == path]
        if method:
            filtered = [r for r in filtered if r.method == method]
        if status_code:
            filtered = [r for r in filtered if r.status_code == status_code]

        return [
            {
                "path": r.path,
                "method": r.method,
                "status_code": r.status_code,
                "duration_ms": round(r.duration_ms, 2),
                "timestamp": r.timestamp.isoformat(),
                "store_id": r.store_id,
            }
            for r in filtered[-limit:]
        ]

    def get_summary(self) -> Dict:
        """Get a summary of overall performance"""
        total_requests = sum(s.request_count for s in self.endpoint_stats.values())
        total_errors = sum(s.error_count for s in self.endpoint_stats.values())
        total_duration = sum(s.total_duration_ms for s in self.endpoint_stats.values())

        all_durations = []
        for stats in self.endpoint_stats.values():
            all_durations.extend(stats.durations)

        return {
            "total_requests": total_requests,
            "total_errors": total_errors,
            "error_rate": round((total_errors / total_requests * 100), 2) if total_requests > 0 else 0,
            "avg_duration_ms": round(total_duration / total_requests, 2) if total_requests > 0 else 0,
            "p95_duration_ms": round(statistics.median(sorted(all_durations)[int(len(all_durations) * 0.95):]) if all_durations else 0, 2),
            "endpoints_tracked": len(self.endpoint_stats),
            "slow_endpoints": len(self.get_slow_endpoints()),
            "error_prone_endpoints": len(self.get_error_prone_endpoints()),
        }


# Global performance monitor instance
performance_monitor = PerformanceMonitor()


class PerformanceMonitoringMiddleware:
    """
    Pure ASGI middleware for automatic performance monitoring.

    Tracks all incoming requests and records metrics.
    Adds X-Backend-Duration-Ms header to responses.
    """

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start_time = time.perf_counter()
        status_code = 200

        path = scope.get("path", "")
        method = scope.get("method", "")
        store_id = None
        if "/stores/" in path:
            parts = path.split("/stores/")
            if len(parts) > 1:
                store_part = parts[1].split("/")[0]
                if store_part:
                    store_id = store_part

        user_agent = None
        for key, val in scope.get("headers", []):
            if key == b"user-agent":
                user_agent = val.decode() if isinstance(val, bytes) else val
                break

        async def send_with_duration(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 200)
                duration_ms = (time.perf_counter() - start_time) * 1000
                headers = list(message.get("headers", []))
                headers.append(
                    (b"X-Backend-Duration-Ms", f"{duration_ms:.2f}".encode())
                )
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_duration)
        except Exception:
            status_code = 500
            raise
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000

            performance_monitor.record_request(
                path=path,
                method=method,
                status_code=status_code,
                duration_ms=duration_ms,
                user_agent=user_agent,
                store_id=store_id
            )
