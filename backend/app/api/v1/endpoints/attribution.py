"""Attribution API Endpoints

Handles revenue attribution and billing calculations.
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from uuid import UUID
from typing import Optional, Dict, Any
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db import engine
from app.services.attribution_service import AttributionService
from app.services.billing_service import BillingService
from app.services.database_service import DatabaseService
from app.services.multitenancy_service import StoreService
from app.models.multitenancy import StoreUpdate

router = APIRouter()


class AttributionRequest(BaseModel):
    order_id: str  # External order ID from Shopify (can be integer as string)
    store_id: UUID


class AttributionResponse(BaseModel):
    order_id: str
    message_id: Optional[str]
    revenue_amount: float
    calculated_fee: float
    plan_type: str
    billing_status: str
    attributed_at: str


class AttributionSummaryRequest(BaseModel):
    store_id: UUID
    period: str = "month"  # day, week, month, year


class AttributionSummaryResponse(BaseModel):
    period: str
    start_date: str
    end_date: str
    total_orders: int
    total_revenue: float
    total_fees: float
    avg_fee_percentage: float
    free_tier_orders: int
    remaining_free_tier: float


@router.post("/attribute", response_model=AttributionResponse)
async def attribute_order(request: AttributionRequest):
    """
    Manually trigger attribution for an order.
    
    This is useful for:
    - Backfilling historical orders
    - Re-processing failed attributions
    - Testing attribution logic
    """
    result = await AttributionService.attribute_order_to_message(
        request.order_id, 
        request.store_id
    )
    
    if not result:
        raise HTTPException(
            status_code=404, 
            detail="Order could not be attributed. Either order not found, no qualifying message within 7 days, or already attributed."
        )
    
    return AttributionResponse(**result)


@router.post("/order", response_model=AttributionResponse)
async def attribute_order_simple(order_id: str, store_id: UUID):
    """
    Simple order attribution endpoint for webhook workers.
    
    Query parameters:
    - order_id: External order ID from Shopify (e.g., "6876175794433")
    - store_id: UUID of the store
    
    This endpoint is called by the Shopify webhook worker when an order is created.
    """
    result = await AttributionService.attribute_order_to_message(order_id, store_id)
    
    if not result:
        raise HTTPException(
            status_code=404, 
            detail="Order could not be attributed. Either order not found, no qualifying message within 7 days, or already attributed."
        )
    
    return AttributionResponse(**result)


@router.get("/summary/{store_id}", response_model=AttributionSummaryResponse)
async def get_attribution_summary(store_id: UUID, period: str = "month"):
    """
    Get attribution summary for a store.
    
    Returns:
    - Total orders attributed
    - Total revenue attributed
    - Total fees calculated
    - Remaining free tier amount
    """
    if period not in ["day", "week", "month", "year"]:
        raise HTTPException(
            status_code=400,
            detail="Period must be one of: day, week, month, year"
        )
    
    summary = await AttributionService.get_attribution_summary(store_id, period)
    return AttributionSummaryResponse(**summary)


@router.post("/process-pending")
async def process_pending_orders(background_tasks: BackgroundTasks):
    """
    Process all pending orders that haven't been attributed yet.
    
    This runs as a background task and processes up to 100 orders.
    Useful for batch backfilling or periodic attribution runs.
    """
    # Run in background to avoid timeout
    background_tasks.add_task(AttributionService.process_pending_orders)
    
    return {
        "status": "processing",
        "message": "Pending orders are being processed in the background",
        "started_at": datetime.now(timezone.utc).isoformat()
    }


@router.get("/remaining-free-tier/{store_id}")
async def get_remaining_free_tier(store_id: UUID):
    """
    Get remaining free tier amount for a store.
    
    For Starter plan: Returns remaining amount of the $200 monthly free tier.
    For Growth plan: Returns 0 (no free tier).
    """
    remaining = await AttributionService.get_remaining_free_tier(store_id)
    
    return {
        "store_id": str(store_id),
        "remaining_free_tier": remaining,
        "currency": "USD",
        "resets_at": get_month_end().isoformat()
    }


def get_month_end() -> datetime:
    """Get the last day of current month"""
    now = datetime.now(timezone.utc)
    if now.month == 12:
        return now.replace(year=now.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        return now.replace(month=now.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)


def format_recovery_time(time_diff: timedelta) -> str:
    """
    Format a timedelta as a human-readable recovery time string.
    
    Examples:
        - 30 minutes -> "30 minutes"
        - 2 hours -> "2 hours"
        - 1 day -> "1 day"
        - 2 days 3 hours -> "2 days"
    """
    total_seconds = int(time_diff.total_seconds())
    
    if total_seconds < 60:
        return "Less than a minute"
    
    minutes = total_seconds // 60
    hours = minutes // 60
    days = hours // 24
    
    if days > 0:
        return f"{days} day{'s' if days > 1 else ''}"
    elif hours > 0:
        remaining_minutes = minutes % 60
        if remaining_minutes > 0:
            return f"{hours} hour{'s' if hours > 1 else ''} {remaining_minutes} min"
        return f"{hours} hour{'s' if hours > 1 else ''}"
    else:
        return f"{minutes} minute{'s' if minutes > 1 else ''}"


def get_recovery_time_for_order(store_id: UUID, order_id: str) -> Optional[str]:
    """
    Calculate the recovery time for an order by finding the time difference
    between when the AI message was sent and when the order was completed.
    
    Returns:
        Human-readable recovery time string (e.g., "2 hours", "1 day")
        or None if no message found
    """
    with Session(engine) as session:
        try:
            # Get order details including ordered_at and customer_id
            order_result = session.execute(
                text("""
                    SELECT o.ordered_at, o.customer_id, c.id as customer_uuid
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.id
                    WHERE o.external_order_id = :order_id AND o.store_id = :store_id
                """),
                {"order_id": order_id, "store_id": str(store_id)}
            )
            order_row = order_result.fetchone()
            
            if not order_row:
                return None
            
            ordered_at, customer_id, customer_uuid = order_row
            
            # Find the most recent message sent to this customer before the order
            # within the attribution window (7 days)
            message_result = session.execute(
                text("""
                    SELECT m.sent_at
                    FROM messages m
                    WHERE m.customer_id = :customer_id
                    AND m.store_id = :store_id
                    AND m.sent_at < :ordered_at
                    AND m.sent_at >= :window_start
                    ORDER BY m.sent_at DESC
                    LIMIT 1
                """),
                {
                    "customer_id": str(customer_uuid),
                    "store_id": str(store_id),
                    "ordered_at": ordered_at,
                    "window_start": ordered_at - timedelta(days=7)
                }
            )
            message_row = message_result.fetchone()
            
            if not message_row:
                return None
            
            message_sent_at = message_row[0]
            
            # Calculate time difference
            time_diff = ordered_at - message_sent_at
            
            return format_recovery_time(time_diff)
            
        except Exception as e:
            print(f"⚠️ Error calculating recovery time: {e}")
            return None


# Webhook endpoint for order completion
@router.post("/webhook/order-completed")
async def order_completed_webhook(payload: Dict[Any, Any]):
    """
    Webhook endpoint called when an order is completed.
    
    This is called by the Shopify webhook handler or internal order processing.
    Automatically triggers attribution for the order and checks for first sale.
    
    Expected payload:
    {
        "order_id": "uuid",
        "store_id": "uuid",
        "customer_id": "uuid",
        "total_amount": 99.99,
        "ordered_at": "2024-01-15T10:30:00Z"
    }
    """
    order_id = payload.get("order_id")
    store_id = payload.get("store_id")
    total_amount = payload.get("total_amount", 0)
    customer_id = payload.get("customer_id")
    
    if not order_id or not store_id:
        raise HTTPException(
            status_code=400,
            detail="Missing required fields: order_id, store_id"
        )
    
    # Check for first sale celebration
    try:
        store = await StoreService.get_store(UUID(store_id))
        if store and not store.first_sale_recovered:
            # This is the first sale! Update the store
            print(f"🎉 First sale detected for store {store.domain}! Amount: ${total_amount}")
            
            # Get customer name if available
            customer_name = "Customer"
            if customer_id:
                customer = await DatabaseService.get_customer(customer_id)
                if customer:
                    customer_name = customer.get("name") or customer.get("first_name") or "Customer"
            
            # Calculate actual recovery time (time between message sent and order completed)
            recovery_time = get_recovery_time_for_order(UUID(store_id), str(order_id))
            if not recovery_time:
                recovery_time = "Just now"  # Fallback if no message found
            
            store_update = StoreUpdate(
                first_sale_recovered=True,
                first_sale_celebration_shown=False,  # Will be shown when user opens dashboard
                first_sale_amount=float(total_amount) if total_amount else 0,
                first_sale_customer_name=customer_name,
                first_sale_recovery_time=recovery_time,
                first_sale_campaign="Cart Recovery",
                first_sale_recovered_at=datetime.now(timezone.utc)
            )
            await StoreService.update_store(UUID(store_id), store_update)
            print(f"✅ First sale recorded for {store.domain} (recovery time: {recovery_time})")
    except Exception as e:
        print(f"⚠️ Error checking first sale: {e}")
        # Don't fail the webhook if first sale check fails
    
    # Trigger attribution
    result = await AttributionService.attribute_order_to_message(
        UUID(order_id),
        UUID(store_id)
    )
    
    if result:
        return {
            "status": "attributed",
            "attribution": result,
            "first_sale": not store.first_sale_recovered if store else False
        }
    else:
        return {
            "status": "not_attributed",
            "message": "Order could not be attributed. No qualifying message found within 7-day window or order already attributed."
        }


# Billing dashboard data
@router.get("/dashboard/{store_id}")
async def get_billing_dashboard(store_id: UUID):
    """
    Get comprehensive billing dashboard data for a store.
    
    Returns:
    - Current plan details
    - Attribution summary for current month
    - Recent attributed orders
    - Fee breakdown
    """
    # Get store billing info
    billing_info = await BillingService.get_store_billing_info(store_id)
    
    # Get attribution summary for current month
    summary = await AttributionService.get_attribution_summary(store_id, "month")
    
    return {
        "store_id": str(store_id),
        "plan": billing_info.get("plan", {}),
        "subscription": billing_info.get("subscription", {}),
        "current_month": summary,
        "next_billing_date": get_month_end().isoformat(),
        "currency": "USD"
    }
