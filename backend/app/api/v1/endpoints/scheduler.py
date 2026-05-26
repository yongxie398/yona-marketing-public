"""
Campaign Scheduler API Endpoints

Provides endpoints to:
- Manually trigger scheduler processing
- View scheduled campaigns
- Update campaign delay configurations
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone, timedelta
from uuid import UUID

from app.services.campaign_scheduler import campaign_scheduler
from app.core.config import settings
from app.api.deps import require_api_key

router = APIRouter()


class DelayConfig(BaseModel):
    """Configuration for campaign delays"""
    days: int = 0
    hours: int = 0
    minutes: int = 0


class SchedulerStatus(BaseModel):
    """Scheduler status response"""
    running: bool
    interval_seconds: int
    delay_config: Dict[str, Dict[str, int]]


class ScheduledCampaign(BaseModel):
    """Scheduled campaign info"""
    id: str
    campaign_type: str
    store_id: str
    scheduled_at: datetime
    decision_reason: Optional[str] = None


@router.get("/status", response_model=SchedulerStatus)
async def get_scheduler_status(authenticated: bool = Depends(require_api_key)):
    """Get current scheduler status and configuration"""
    return SchedulerStatus(
        running=campaign_scheduler.running,
        interval_seconds=campaign_scheduler.interval_seconds,
        delay_config=campaign_scheduler.delay_config
    )


@router.post("/trigger")
async def trigger_scheduler(background_tasks: BackgroundTasks, authenticated: bool = Depends(require_api_key)):
    """
    Manually trigger scheduler to process due campaigns.
    This runs in the background and won't block the response.
    """
    async def process():
        await campaign_scheduler._process_scheduled_campaigns()
    
    background_tasks.add_task(process)
    
    return {
        "status": "triggered",
        "message": "Scheduler is processing scheduled campaigns in the background"
    }


@router.get("/scheduled", response_model=List[ScheduledCampaign])
async def get_scheduled_campaigns(limit: int = 100, authenticated: bool = Depends(require_api_key)):
    """
    Get list of scheduled campaigns that haven't been executed yet.
    
    Args:
        limit: Maximum number of campaigns to return (default: 100)
    """
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from app.db import engine
    
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, campaign_type, store_id, scheduled_at, decision_reason
                FROM ai_decisions
                WHERE decision_type = 'send'
                AND scheduled_at > NOW()
                AND id NOT IN (
                    SELECT decision_id FROM messages 
                    WHERE decision_id IS NOT NULL
                )
                ORDER BY scheduled_at ASC
                LIMIT :limit
            """),
            {"limit": limit}
        )
        
        rows = result.fetchall()
        
    campaigns = []
    for row in rows:
        campaigns.append(ScheduledCampaign(
            id=str(row[0]),
            campaign_type=row[1],
            store_id=str(row[2]),
            scheduled_at=row[3],
            decision_reason=row[4]
        ))
    
    return campaigns


@router.post("/config/delays")
async def update_delay_config(config: Dict[str, DelayConfig], authenticated: bool = Depends(require_api_key)):
    """
    Update delay configuration for campaign types.
    
    Example:
    ```json
    {
        "post_purchase": {"days": 7, "hours": 0, "minutes": 0},
        "cart_abandonment": {"days": 0, "hours": 1, "minutes": 0},
        "browse_abandonment": {"days": 0, "hours": 4, "minutes": 0}
    }
    ```
    
    Note: Changes take effect immediately for new campaigns.
    Existing scheduled campaigns keep their original schedule.
    """
    valid_types = ['post_purchase', 'cart_abandonment', 'browse_abandonment', 're_engagement']
    
    for campaign_type, delay in config.items():
        if campaign_type not in valid_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid campaign type: {campaign_type}. Valid types: {valid_types}"
            )
        
        # Update the scheduler's config
        campaign_scheduler.delay_config[campaign_type] = {
            'days': delay.days,
            'hours': delay.hours,
            'minutes': delay.minutes
        }
    
    return {
        "status": "updated",
        "message": "Delay configuration updated successfully",
        "new_config": campaign_scheduler.delay_config
    }


@router.get("/config/delays")
async def get_delay_config(authenticated: bool = Depends(require_api_key)):
    """Get current delay configuration for all campaign types"""
    return {
        "delay_config": campaign_scheduler.delay_config,
        "environment_defaults": {
            "post_purchase": {
                "days": settings.POST_PURCHASE_DELAY_DAYS,
                "hours": settings.POST_PURCHASE_DELAY_HOURS,
                "minutes": settings.POST_PURCHASE_DELAY_MINUTES
            },
            "cart_abandonment": {
                "days": settings.CART_ABANDONMENT_DELAY_DAYS,
                "hours": settings.CART_ABANDONMENT_DELAY_HOURS,
                "minutes": settings.CART_ABANDONMENT_DELAY_MINUTES
            },
            "browse_abandonment": {
                "days": settings.BROWSE_ABANDONMENT_DELAY_DAYS,
                "hours": settings.BROWSE_ABANDONMENT_DELAY_HOURS,
                "minutes": settings.BROWSE_ABANDONMENT_DELAY_MINUTES
            },
            "re_engagement": {
                "days": settings.RE_ENGAGEMENT_DELAY_DAYS,
                "hours": settings.RE_ENGAGEMENT_DELAY_HOURS,
                "minutes": settings.RE_ENGAGEMENT_DELAY_MINUTES
            }
        }
    }


@router.post("/schedule/{campaign_type}")
async def schedule_campaign_manually(
    campaign_type: str,
    store_id: UUID,
    customer_id: UUID,
    custom_delay_minutes: Optional[int] = None,
    authenticated: bool = Depends(require_api_key)
):
    """
    Manually schedule a campaign for a customer.
    
    Args:
        campaign_type: Type of campaign (post_purchase, cart_abandonment, etc.)
        store_id: Store UUID
        customer_id: Customer UUID
        custom_delay_minutes: Optional custom delay (uses config default if not provided)
    """
    valid_types = ['post_purchase', 'cart_abandonment', 'browse_abandonment', 're_engagement']
    
    if campaign_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid campaign type: {campaign_type}. Valid types: {valid_types}"
        )
    
    # Schedule the campaign
    decision_id = await campaign_scheduler.schedule_campaign(
        store_id=str(store_id),
        customer_id=str(customer_id),
        campaign_type=campaign_type,
        context={"manual": True, "scheduled_at": datetime.now(timezone.utc).isoformat()},
        custom_delay_minutes=custom_delay_minutes
    )
    
    if not decision_id:
        raise HTTPException(
            status_code=500,
            detail="Failed to schedule campaign"
        )
    
    # Calculate when it will be sent
    delay = custom_delay_minutes or await campaign_scheduler.get_delay_for_campaign(campaign_type)
    scheduled_time = datetime.now(timezone.utc) + timedelta(minutes=delay)
    
    return {
        "status": "scheduled",
        "decision_id": decision_id,
        "campaign_type": campaign_type,
        "scheduled_at": scheduled_time,
        "delay_minutes": delay
    }


@router.post("/subscription-sync/{store_id}")
async def sync_subscription(store_id: UUID, authenticated: bool = Depends(require_api_key)):
    """
    Manually trigger subscription sync for a specific store.
    
    This syncs the local subscription state with Shopify, including:
    - Applying any scheduled plan changes
    - Updating subscription IDs if they changed
    - Reconciling subscription status
    
    Args:
        store_id: Store UUID to sync
    """
    from app.services.subscription_sync_scheduler import subscription_sync_scheduler
    
    result = await subscription_sync_scheduler.sync_single_subscription(store_id)
    
    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=result.get("message", "Failed to sync subscription")
        )
    
    return result


@router.get("/subscription-sync/status")
async def get_sync_status(authenticated: bool = Depends(require_api_key)):
    """
    Get subscription sync scheduler status and configuration.
    """
    from app.services.subscription_sync_scheduler import subscription_sync_scheduler
    
    return {
        "running": subscription_sync_scheduler.running,
        "interval_seconds": subscription_sync_scheduler.interval_seconds
    }
