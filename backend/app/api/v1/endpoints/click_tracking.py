"""
Click Tracking API Endpoints for Post-Purchase Campaign V1.1

This module provides:
1. Click tracking redirect endpoint (/click/{token})
2. Click event logging
3. Metrics retrieval for dashboard
"""

from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import RedirectResponse
from typing import Optional, Dict, Any
from uuid import UUID
import logging

from app.services.tracking_link_service import tracking_link_service
from app.services.tracking_token_service import tracking_token_service
from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(tags=["click-tracking"])


@router.get("/click/{token}")
async def track_click_and_redirect(
    token: str,
    request: Request
):
    """
    Track email click and redirect to original URL.
    
    This endpoint:
    1. Validates the tracking token
    2. Logs the click event with metadata (IP, user agent)
    3. Redirects to the original URL with UTM parameters
    
    Args:
        token: The tracking token from the email link
        
    Returns:
        302 Redirect to the original URL with UTM parameters
    """
    logger.info(f"Received click tracking request with token: {token[:50]}...")
    
    # Validate token first
    payload = tracking_token_service.validate_token(token)
    
    if not payload:
        logger.warning(f"Invalid or expired tracking token: {token[:50]}...")
        # Try to extract original URL from token for fallback
        try:
            parts = token.split('.')
            if len(parts) == 2:
                import base64
                import json
                encoded_payload = parts[0]
                # Add padding if needed
                padding = 4 - len(encoded_payload) % 4
                if padding != 4:
                    encoded_payload += '=' * padding
                payload_json = base64.urlsafe_b64decode(encoded_payload)
                payload_dict = json.loads(payload_json)
                original_url = payload_dict.get('original_url', '')
                if original_url:
                    logger.info(f"Redirecting to original URL despite invalid token: {original_url[:60]}...")
                    return RedirectResponse(url=original_url, status_code=302)
        except Exception as e:
            logger.error(f"Failed to extract fallback URL: {e}")
        
        # Ultimate fallback
        raise HTTPException(status_code=400, detail="Invalid or expired tracking link")
    
    # Log click event
    try:
        click_event = await tracking_link_service.log_click_event(
            tracking_token=token,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            referrer=request.headers.get("referer")
        )
        
        if click_event:
            logger.info(f"Click logged: message={click_event['email_id']}, customer={click_event['customer_id']}")
        else:
            logger.warning(f"Failed to log click event for token: {token[:50]}...")
            
    except Exception as e:
        logger.error(f"Error logging click: {e}")
        # Continue with redirect even if logging fails
    
    # Generate UTM URL for tracking in analytics
    redirect_url = tracking_token_service.generate_utm_url(
        original_url=payload.original_url,
        campaign_type=payload.campaign_type,
        message_id=payload.message_id
    )
    
    # Clean URL
    redirect_url = redirect_url.strip().strip('`').strip()
    
    logger.info(f"Redirecting to: {redirect_url[:80]}...")
    
    return RedirectResponse(url=redirect_url, status_code=302)


@router.get("/metrics/{store_id}")
async def get_tracking_metrics(
    store_id: UUID,
    campaign_type: Optional[str] = None,
    days: int = 30
):
    """
    Get tracking metrics for a store.
    
    Returns:
        - emails_sent: Total emails sent
        - emails_clicked: Total unique clicks
        - ctr_percentage: Click-through rate
        - attributed_revenue: Revenue attributed to emails
        - conversions: Number of attributed orders
    
    Query parameters:
        - campaign_type: Filter by campaign type (post_purchase, cart_abandonment, etc.)
        - days: Number of days to look back (default: 30)
    """
    logger.info(f"Getting tracking metrics for store {store_id}")
    
    metrics = await tracking_link_service.get_tracking_metrics(
        store_id=store_id,
        campaign_type=campaign_type,
        days=days
    )
    
    return metrics


@router.get("/metrics/{store_id}/post-purchase")
async def get_post_purchase_metrics(
    store_id: UUID,
    days: int = 30
):
    """
    Get post-purchase campaign specific metrics.
    
    This is a convenience endpoint that filters for post_purchase campaigns only.
    """
    return await get_tracking_metrics(
        store_id=store_id,
        campaign_type="post_purchase",
        days=days
    )


@router.get("/click-events/{store_id}")
async def get_click_events(
    store_id: UUID,
    customer_id: Optional[UUID] = None,
    days: int = 7,
    limit: int = 100
):
    """
    Get recent click events for a store.
    
    This endpoint is useful for debugging and analytics.
    
    Query parameters:
        - customer_id: Filter by specific customer
        - days: Number of days to look back (default: 7)
        - limit: Maximum number of events to return (default: 100)
    """
    logger.info(f"Getting click events for store {store_id}")
    
    if customer_id:
        events = await tracking_link_service.get_click_events_for_customer(
            customer_id=customer_id,
            days=days
        )
    else:
        # Get all events for store (would need to implement this method)
        events = []
    
    return {
        "store_id": str(store_id),
        "customer_id": str(customer_id) if customer_id else None,
        "period_days": days,
        "events": events[:limit]
    }


@router.get("/test-token/{token}")
async def test_tracking_token(token: str):
    """
    Test endpoint for validating tracking tokens (development only).
    
    Returns token payload without redirecting.
    """
    from datetime import datetime
    
    payload = tracking_token_service.validate_token(token)
    
    if not payload:
        return {
            "valid": False,
            "error": "Invalid or expired token"
        }
    
    return {
        "valid": True,
        "payload": {
            "store_id": payload.store_id,
            "customer_id": payload.customer_id,
            "message_id": payload.message_id,
            "campaign_type": payload.campaign_type,
            "original_url": payload.original_url,
            "exp": payload.exp,
            "expires_at": datetime.fromtimestamp(payload.exp).isoformat() if payload.exp else None
        }
    }
