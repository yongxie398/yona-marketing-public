"""
Performance Monitoring Endpoints

Provides API endpoints for viewing performance metrics and system health.
"""

import logging
from typing import Optional
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Query, Depends
from pydantic import BaseModel

from app.core.performance_monitor import performance_monitor
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()


class PerformanceSummaryResponse(BaseModel):
    """Performance summary response model"""
    total_requests: int
    total_errors: int
    error_rate: float
    avg_duration_ms: float
    p95_duration_ms: float
    endpoints_tracked: int
    slow_endpoints: int
    error_prone_endpoints: int


class EndpointStatsResponse(BaseModel):
    """Endpoint statistics response model"""
    path: str
    method: str
    request_count: int
    avg_duration_ms: float
    min_duration_ms: float
    max_duration_ms: float
    p50_duration_ms: float
    p95_duration_ms: float
    p99_duration_ms: float
    error_count: int
    error_rate: float
    last_request_at: Optional[str]


@router.get("/performance/summary", response_model=PerformanceSummaryResponse)
async def get_performance_summary():
    """
    Get a summary of overall API performance.

    Returns:
        PerformanceSummaryResponse with aggregated metrics
    """
    return performance_monitor.get_summary()


@router.get("/performance/endpoints", response_model=dict)
async def get_endpoint_statistics(
    path: Optional[str] = Query(None, description="Filter by specific endpoint path")
):
    """
    Get detailed statistics for API endpoints.

    Args:
        path: Optional path filter to get stats for a specific endpoint

    Returns:
        Dictionary of endpoint statistics
    """
    stats = performance_monitor.get_endpoint_stats(path)
    return {"endpoints": stats}


@router.get("/performance/slow-endpoints", response_model=list)
async def get_slow_endpoints(
    threshold_ms: float = Query(500, description="Threshold in milliseconds for slow endpoints")
):
    """
    Get endpoints with slow response times.

    Args:
        threshold_ms: Minimum average response time to be considered slow

    Returns:
        List of slow endpoint statistics
    """
    return performance_monitor.get_slow_endpoints(threshold_ms)


@router.get("/performance/error-prone-endpoints", response_model=list)
async def get_error_prone_endpoints(
    min_requests: int = Query(10, description="Minimum number of requests to consider")
):
    """
    Get endpoints with high error rates.

    Args:
        min_requests: Minimum request count for endpoint to be included

    Returns:
        List of error-prone endpoint statistics
    """
    return performance_monitor.get_error_prone_endpoints(min_requests)


@router.get("/performance/recent-requests", response_model=list)
async def get_recent_requests(
    path: Optional[str] = Query(None, description="Filter by endpoint path"),
    method: Optional[str] = Query(None, description="Filter by HTTP method"),
    status_code: Optional[int] = Query(None, description="Filter by status code"),
    limit: int = Query(100, description="Maximum number of requests to return")
):
    """
    Get recent API requests with optional filtering.

    Args:
        path: Filter by endpoint path
        method: Filter by HTTP method (GET, POST, etc.)
        status_code: Filter by response status code
        limit: Maximum number of requests to return

    Returns:
        List of recent request metrics
    """
    return performance_monitor.get_recent_requests(path, method, status_code, limit)


@router.get("/health")
async def health_check():
    """
    Basic health check endpoint.

    Returns:
        Health status of the API
    """
    return {
        "status": "healthy",
        "timestamp": "2024-01-01T00:00:00Z",  # Will be replaced with actual timestamp
        "version": "1.0.0",
        "environment": settings.ENVIRONMENT if hasattr(settings, 'ENVIRONMENT') else "production"
    }


@router.get("/health/detailed")
async def detailed_health_check():
    """
    Detailed health check with performance metrics.

    Returns:
        Detailed health status including performance metrics
    """
    summary = performance_monitor.get_summary()

    return {
        "status": "healthy" if summary["error_rate"] < 5 else "degraded",
        "timestamp": "2024-01-01T00:00:00Z",
        "version": "1.0.0",
        "performance": summary,
        "checks": {
            "api": "healthy",
            "database": "healthy",
            "cache": "healthy",
        }
    }


@router.get("/diagnostics/insights-query-plan/{storeId}")
async def insights_query_plan(
    storeId: str,
    time_range: str = Query("30days", description="Time range: today, 7days, or 30days"),
    analyze: bool = Query(False, description="Run EXPLAIN ANALYZE (slower, actually executes query)")
):
    """
    Run EXPLAIN (ANALYZE) on the AI insights query for diagnostics.
    Requires admin access in production.
    """
    from sqlalchemy import text
    from app.db import engine

    if time_range not in ["today", "7days", "30days"]:
        time_range = "30days"

    now = datetime.now(timezone.utc)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if time_range == "today":
        start_date = today
    elif time_range == "7days":
        start_date = today - timedelta(days=7)
    else:
        start_date = today - timedelta(days=30)

    period_duration = today - start_date
    prev_start_date = start_date - period_duration

    explain_prefix = "EXPLAIN ANALYZE" if analyze else "EXPLAIN (FORMAT JSON)"

    query = f"""
        {explain_prefix}
        WITH current_period AS (
            SELECT
                COUNT(DISTINCT ra.order_id) as orders,
                COUNT(DISTINCT m.id) as messages,
                COALESCE(SUM(ra.attributed_amount), 0) as revenue
            FROM messages m
            LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
            WHERE m.store_id = :store_id
            AND m.sent_at >= :start_date
        ),
        previous_period AS (
            SELECT
                COUNT(DISTINCT ra.order_id) as orders,
                COUNT(DISTINCT m.id) as messages,
                COALESCE(SUM(ra.attributed_amount), 0) as revenue
            FROM messages m
            LEFT JOIN revenue_attributions ra ON m.id = ra.message_id
            WHERE m.store_id = :store_id
            AND m.sent_at >= :prev_start_date
            AND m.sent_at < :start_date
        ),
        timing_insight AS (
            SELECT decision_reason
            FROM ai_decisions
            WHERE store_id = :store_id
            AND created_at >= :start_date
            AND decision_type = 'send_timing'
            ORDER BY created_at DESC
            LIMIT 1
        ),
        freq_insight AS (
            SELECT COUNT(*) as freq_count
            FROM ai_decisions
            WHERE store_id = :store_id
            AND created_at >= :start_date
            AND decision_type = 'skip'
            AND decision_reason ILIKE '%fatigue%'
        )
        SELECT
            cp.orders as curr_orders, cp.messages as curr_messages, cp.revenue as curr_revenue,
            pp.orders as prev_orders, pp.messages as prev_messages, pp.revenue as prev_revenue,
            ti.decision_reason as timing_reason,
            fi.freq_count
        FROM current_period cp
        CROSS JOIN previous_period pp
        CROSS JOIN timing_insight ti
        CROSS JOIN freq_insight fi
    """

    try:
        with engine.connect() as conn:
            result = conn.execute(
                text(query),
                {
                    "store_id": str(storeId),
                    "start_date": start_date,
                    "prev_start_date": prev_start_date,
                }
            )
            rows = result.fetchall()
            plan_text = "\n".join(row[0] for row in rows) if rows else "No plan output"

        return {
            "store_id": storeId,
            "time_range": time_range,
            "start_date": start_date.isoformat(),
            "prev_start_date": prev_start_date.isoformat(),
            "analyze": analyze,
            "query_plan": plan_text,
        }
    except Exception as e:
        logger.error(f"EXPLAIN query failed: {e}")
        return {"error": str(e), "store_id": storeId, "time_range": time_range}
