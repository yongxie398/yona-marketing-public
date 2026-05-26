"""
Abandonment Campaign Health Check Endpoint

Provides health checks for abandonment campaign components:
- Campaign scheduler delays
- Product view tracker
- Campaign superseding service
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, List
from datetime import datetime, timezone
from uuid import UUID

from app.services.campaign_scheduler import campaign_scheduler
from app.services.product_view_tracker import product_view_tracker
from app.services.campaign_supersede_service import campaign_supersede_service
from app.services.abandonment_campaign_metrics import abandonment_campaign_metrics
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter()


class HealthStatus(BaseModel):
    """Individual component health status"""
    status: str  # "healthy", "degraded", "unhealthy"
    message: str
    details: Dict[str, Any] = {}


class AbandonmentCampaignHealthResponse(BaseModel):
    """Overall health check response"""
    overall_status: str
    timestamp: str
    components: Dict[str, HealthStatus]
    metrics: Dict[str, Any]


def _check_database_connection() -> bool:
    """Check if database connection is working."""
    try:
        with Session(engine) as session:
            result = session.execute(text("SELECT 1"))
            return result.fetchone() is not None
    except Exception:
        return False


@router.get("/health", response_model=AbandonmentCampaignHealthResponse)
async def abandonment_campaign_health_check():
    """
    Health check for abandonment campaign components.

    Checks the following components:
    - Campaign scheduler delays configuration
    - Product view tracker database connectivity
    - Campaign superseding service configuration

    Returns overall health status and individual component statuses.
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    components = {}
    overall_status = "healthy"

    # Check database connectivity first
    db_healthy = _check_database_connection()
    if not db_healthy:
        return AbandonmentCampaignHealthResponse(
            overall_status="unhealthy",
            timestamp=timestamp,
            components={
                "database": HealthStatus(
                    status="unhealthy",
                    message="Database connection failed",
                    details={}
                )
            },
            metrics=abandonment_campaign_metrics.get_metrics()
        )

    # Check Campaign Scheduler
    try:
        delay_config = campaign_scheduler.delay_config
        scheduler_healthy = bool(delay_config and len(delay_config) > 0)
        components["campaign_scheduler"] = HealthStatus(
            status="healthy" if scheduler_healthy else "degraded",
            message="Campaign scheduler delays configured" if scheduler_healthy else "No delay configurations found",
            details={
                "configured_campaign_types": list(delay_config.keys()),
                "interval_seconds": campaign_scheduler.interval_seconds,
                "running": campaign_scheduler.running
            }
        )
        if not scheduler_healthy:
            overall_status = "degraded"
    except Exception as e:
        components["campaign_scheduler"] = HealthStatus(
            status="unhealthy",
            message=f"Campaign scheduler check failed: {str(e)}",
            details={}
        )
        overall_status = "unhealthy"

    # Check Campaign Superseding Service
    try:
        # Verify superseding service configuration
        event_groups = campaign_supersede_service.EVENT_GROUPS
        supersede_map = campaign_supersede_service.SUPERSEDE_MAP
        supersede_healthy = bool(event_groups and supersede_map)
        components["campaign_superseding_service"] = HealthStatus(
            status="healthy" if supersede_healthy else "degraded",
            message="Campaign superseding service configured" if supersede_healthy else "No superseding configuration found",
            details={
                "event_groups": {k: list(v) for k, v in event_groups.items()},
                "supersede_rules_count": len(supersede_map)
            }
        )
        if not supersede_healthy and overall_status == "healthy":
            overall_status = "degraded"
    except Exception as e:
        components["campaign_superseding_service"] = HealthStatus(
            status="unhealthy",
            message=f"Campaign superseding service check failed: {str(e)}",
            details={}
        )
        overall_status = "unhealthy"

    # Check Product View Tracker
    try:
        session_window = product_view_tracker.SESSION_WINDOW_MINUTES
        # Try to query the product view sessions table
        with Session(engine) as session:
            result = session.execute(text("""
                SELECT COUNT(*) FROM product_view_sessions
                WHERE last_activity_at >= NOW() - INTERVAL '1 hour'
            """))
            active_sessions = result.fetchone()[0]

        components["product_view_tracker"] = HealthStatus(
            status="healthy",
            message="Product view tracker operational",
            details={
                "session_window_minutes": session_window,
                "active_sessions_last_hour": active_sessions
            }
        )
    except Exception as e:
        components["product_view_tracker"] = HealthStatus(
            status="unhealthy",
            message=f"Product view tracker check failed: {str(e)}",
            details={"session_window_minutes": getattr(product_view_tracker, 'SESSION_WINDOW_MINUTES', 60)}
        )
        overall_status = "unhealthy"

    # Get current metrics
    metrics = abandonment_campaign_metrics.get_metrics()

    return AbandonmentCampaignHealthResponse(
        overall_status=overall_status,
        timestamp=timestamp,
        components=components,
        metrics=metrics
    )


@router.get("/health/metrics")
async def get_abandonment_campaign_metrics():
    """
    Get current abandonment campaign metrics.

    Returns the current values of all tracked metrics including:
    - Events deduplicated
    - Campaigns superseded
    - Browse abandonment sessions started
    - Browse abandonment campaigns triggered
    - Cart abandonment campaigns triggered
    """
    return abandonment_campaign_metrics.get_metrics()


@router.post("/health/metrics/reset")
async def reset_abandonment_campaign_metrics():
    """
    Reset all abandonment campaign metrics counters to zero.

    Use with caution - this will clear all accumulated metrics.
    """
    abandonment_campaign_metrics.reset_metrics()
    return {
        "status": "reset",
        "message": "All metrics counters have been reset to zero",
        "metrics": abandonment_campaign_metrics.get_metrics()
    }


@router.get("/health/component/{component_name}")
async def get_component_health(component_name: str):
    """
    Get detailed health information for a specific component.

    Available components:
    - campaign_scheduler
    - campaign_superseding_service
    - product_view_tracker
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    if component_name == "campaign_scheduler":
        return {
            "component": component_name,
            "status": "healthy" if campaign_scheduler.delay_config else "degraded",
            "timestamp": timestamp,
            "details": {
                "running": campaign_scheduler.running,
                "interval_seconds": campaign_scheduler.interval_seconds,
                "delay_config": campaign_scheduler.delay_config,
                "default_delays": {
                    "post_purchase": campaign_scheduler.get_delay_for_campaign("post_purchase"),
                    "cart_abandonment": campaign_scheduler.get_delay_for_campaign("cart_abandonment"),
                    "browse_abandonment": campaign_scheduler.get_delay_for_campaign("browse_abandonment"),
                    "re_engagement": campaign_scheduler.get_delay_for_campaign("re_engagement"),
                }
            }
        }

    elif component_name == "campaign_superseding_service":
        return {
            "component": component_name,
            "status": "healthy",
            "timestamp": timestamp,
            "details": {
                "event_groups": {k: list(v) for k, v in campaign_supersede_service.EVENT_GROUPS.items()},
                "campaign_priority": campaign_supersede_service.CAMPAIGN_PRIORITY,
                "supersede_map": {k: list(v) for k, v in campaign_supersede_service.SUPERSEDE_MAP.items()},
            }
        }

    elif component_name == "product_view_tracker":
        try:
            with Session(engine) as session:
                result = session.execute(text("""
                    SELECT
                        COUNT(*) as total_sessions,
                        COUNT(CASE WHEN last_activity_at >= NOW() - INTERVAL '1 hour' THEN 1 END) as active_sessions,
                        AVG(array_length(product_ids, 1)) as avg_products_per_session
                    FROM product_view_sessions
                """))
                row = result.fetchone()

            return {
                "component": component_name,
                "status": "healthy",
                "timestamp": timestamp,
                "details": {
                    "session_window_minutes": product_view_tracker.SESSION_WINDOW_MINUTES,
                    "total_sessions": row[0] if row else 0,
                    "active_sessions_last_hour": row[1] if row else 0,
                    "avg_products_per_session": float(row[2]) if row and row[2] else 0.0
                }
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error checking product view tracker: {str(e)}")

    else:
        raise HTTPException(status_code=404, detail=f"Unknown component: {component_name}")
