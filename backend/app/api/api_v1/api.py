# API Router - Modular PRD-compliant implementation

from fastapi import APIRouter
from app.api.api_v1.dynamic_router import api_router as dynamic_router
from app.api.v1.endpoints import scheduler
from app.api.v1.endpoints import abandonment_campaign_health
from app.api.v1.endpoints import unsubscribe
from app.api.v1.endpoints import websocket
from app.api.v1.endpoints import monitoring
from app.api.v1.endpoints import open_tracking
from app.api.v1.endpoints import security

api_router = APIRouter()

# Use only PRD-compliant modular endpoints (dynamic routing approach)
api_router.include_router(dynamic_router, prefix="")

# Include scheduler endpoints
api_router.include_router(scheduler.router, prefix="/scheduler", tags=["scheduler"])

# Include abandonment campaign health endpoints
api_router.include_router(
    abandonment_campaign_health.router,
    prefix="/abandonment-campaigns",
    tags=["abandonment-campaigns"]
)

# Include unsubscribe endpoints for public unsubscribe page
# Note: Router paths already include /unsubscribe prefix
api_router.include_router(unsubscribe.router, tags=["unsubscribe"])

# Include WebSocket endpoints for real-time updates
api_router.include_router(websocket.router, tags=["websocket"])

# Include monitoring endpoints for performance metrics
api_router.include_router(monitoring.router, prefix="/monitoring", tags=["monitoring"])

# Include open tracking endpoints for email open tracking pixel
api_router.include_router(open_tracking.router, tags=["open-tracking"])

api_router.include_router(security.router, prefix="/security", tags=["security"])