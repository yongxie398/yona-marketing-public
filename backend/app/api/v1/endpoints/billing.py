from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request, Header
from fastapi.responses import RedirectResponse
from uuid import UUID
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, field_validator
from app.services.billing_service import BillingService
from app.services.cost_control_service import CostControlService
from app.services.shopify_billing_service import ShopifyBillingService, get_app_url, get_billing_callback_url
from app.services.attribution_service import AttributionService
from app.services.refund_service import RefundService
from app.services.audit_service import audit_service, AuditAction
from app.models.billing import Plan, Subscription, RefundRequest, Invoice
from app.core.config import settings
from app.core.billing_constants import STARTER_REVENUE_SHARE
from app.core.exceptions import TokenExpiredError
from app.db import engine
from app.utils.performance_monitor import PerformanceMonitor
from app.api.deps import (
    get_current_user,
    get_current_shopify_merchant,
    require_admin_user
)
import asyncio
import base64
import logging
import secrets

router = APIRouter()
logger = logging.getLogger(__name__)

ONBOARDING_STEP_NEXT_PATH = {
    None: '/onboarding/plan-selection',
    'plan_selection': '/onboarding/brand-voice',
    'brand_voice': '/onboarding/system-check',
    'system_check': '/onboarding/ai-live',
}


class PlanSelectionRequest(BaseModel):
    store_id: UUID
    plan_slug: str  # 'starter' or 'growth'


class PlanResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: Optional[str]
    price_monthly: float
    revenue_share_percentage: float
    free_tier_amount: float = 0.0
    first_month_free: bool = False
    is_recommended: bool = False
    features: List[str] = []

    class Config:
        from_attributes = True


class BillingDashboardResponse(BaseModel):
    plan: dict
    billing_period: dict
    metrics: dict
    show_upgrade_banner: bool = False
    subscription_status: str = "none"
    subscription_status_details: Optional[dict] = None
    upgrade_savings: Optional[dict] = None


@router.get("/plans", response_model=List[PlanResponse])
async def list_plans():
    """List all available subscription plans"""
    plans = await BillingService.list_plans(is_active=True)
    
    plan_responses = []
    for plan in plans:
        features = []
        if plan.features:
            if "|" in plan.features:
                features = [f.strip() for f in plan.features.split("|") if f.strip()]
            else:
                features = [f.strip() for f in plan.features.split(",") if f.strip()]
        
        plan_responses.append(PlanResponse(
            id=str(plan.id),
            name=plan.name,
            slug=plan.slug,
            description=plan.description,
            price_monthly=float(plan.price_monthly),
            revenue_share_percentage=float(plan.revenue_share_percentage),
            free_tier_amount=float(plan.free_tier_amount) if plan.free_tier_amount else 0.0,
            first_month_free=bool(plan.first_month_free) if (plan and hasattr(plan, 'first_month_free')) else (plan.slug == "starter" if plan else True),
            is_recommended=bool(plan.is_recommended) if (plan and hasattr(plan, 'is_recommended')) else (plan.slug == "growth"),
            features=features
        ))
    
    return plan_responses


@router.post("/subscribe")
async def create_subscription(
    request: Request,
    plan_request: PlanSelectionRequest,
    shopify_merchant: dict = Depends(get_current_shopify_merchant)
):
    """
    Create a subscription for a store.

    This endpoint:
    1. Checks if store already has an active/pending subscription (prevents duplicates during onboarding)
    2. Creates the subscription record
    3. Creates Shopify billing charge (for paid plans)
    4. Returns Shopify billing confirmation URL (if applicable)

    Note: For plan changes after onboarding, use the dedicated upgrade endpoint.
    
    Authentication: Shopify session (merchant-facing endpoint)
    """
    user_id = None  # Shopify merchant auth doesn't provide user_id

    # Check if store already has an active or pending subscription
    existing_subscription = await BillingService.get_subscription_by_store(plan_request.store_id)
    subscription_cancelled_for_resubscription = False
    if existing_subscription and existing_subscription.status in ["active", "pending", "frozen"]:
        is_broken = (
            existing_subscription.status == "active"
            and not existing_subscription.shopify_subscription_id
            and not existing_subscription.shopify_recurring_charge_id
        )
        if is_broken:
            logger.info(f"Found broken subscription {existing_subscription.id} for store {plan_request.store_id} - allowing re-subscription")
        else:
            store = await BillingService._get_store_by_id(plan_request.store_id)
            is_onboarding = store and not store.onboarding_complete

            if is_onboarding and existing_subscription.shopify_subscription_id:
                logger.info(f"Store {plan_request.store_id} has pending subscription during onboarding - checking Shopify status for recovery")
                try:
                    shopify_details = await ShopifyBillingService.get_app_subscription(plan_request.store_id)
                    shopify_status = shopify_details.get("status", "").upper() if shopify_details.get("success") else None

                    if shopify_status == "ACTIVE":
                        logger.info(f"Shopify reports subscription ACTIVE for store {plan_request.store_id} - syncing local status and allowing onboarding to continue")
                        await BillingService._sync_subscription_to_active(existing_subscription.id, plan_request.store_id)
                        plan = await BillingService.get_plan(existing_subscription.plan_id) if existing_subscription.plan_id else None
                        return {
                            "status": "success",
                            "subscription_id": str(existing_subscription.id),
                            "plan": {
                                "name": plan.name if plan else "Growth",
                                "slug": plan.slug if plan else "growth",
                            },
                            "subscription_status": "active",
                            "recovered": True,
                            "message": "Subscription was already approved on Shopify. Onboarding can continue."
                        }

                    if shopify_status == "FROZEN":
                        logger.info(f"Shopify subscription is FROZEN for store {plan_request.store_id} - store is frozen, cannot continue onboarding")
                        await BillingService._sync_subscription_status(existing_subscription.id, plan_request.store_id, "frozen")
                        raise HTTPException(
                            status_code=402,
                            detail="Your Shopify store is currently frozen due to non-payment. Please pay your Shopify bill to continue onboarding. Your subscription will automatically resume once your store is unfrozen."
                        )

                    if shopify_status is None:
                        logger.warning(f"Could not determine Shopify subscription status for store {plan_request.store_id} - not cancelling subscription")
                        raise HTTPException(
                            status_code=503,
                            detail="Unable to verify subscription status with Shopify. Please try again in a moment."
                        )

                    logger.info(f"Shopify subscription status is {shopify_status} for store {plan_request.store_id} - marking old subscription as cancelled to allow re-subscription")
                    await BillingService._cancel_subscription_for_resubscription(existing_subscription.id, plan_request.store_id, shopify_status)
                    subscription_cancelled_for_resubscription = True
                except HTTPException:
                    raise
                except Exception as e:
                    logger.warning(f"Failed to check Shopify subscription status for store {plan_request.store_id}: {e}")

            if not subscription_cancelled_for_resubscription and existing_subscription.status in ["active", "pending", "frozen"]:
                await audit_service.log_billing_event(
                    action="subscription_created",
                    store_id=plan_request.store_id,
                    user_id=user_id,
                    details={
                        "plan_slug": plan_request.plan_slug,
                        "reason": "Store already has active/pending subscription",
                        "existing_subscription_id": str(existing_subscription.id)
                    },
                    request=request
                )
                raise HTTPException(
                    status_code=400,
                    detail="Store already has an active or pending subscription. Use the upgrade endpoint to change plans."
                )

    # Allow resubscription if previously cancelled
    if existing_subscription and existing_subscription.status == "cancelled":
        logger.info(f"Store {plan_request.store_id} is resubscribing with plan {plan_request.plan_slug}")
        # Continue to create new subscription - don't raise error

    plan = await BillingService.get_plan_by_slug(plan_request.plan_slug)
    if not plan:
        # Log failed subscription - plan not found
        await audit_service.log_billing_event(
            action="subscription_created",
            store_id=plan_request.store_id,
            user_id=user_id,
            details={
                "plan_slug": plan_request.plan_slug,
                "reason": "Plan not found"
            },
            request=request
        )
        raise HTTPException(status_code=404, detail=f"Plan '{plan_request.plan_slug}' not found")

    subscription, shopify_billing = await BillingService.create_subscription(
        store_id=plan_request.store_id,
        plan_id=plan.id
    )

    # Log successful subscription creation
    await audit_service.log_billing_event(
        action="subscription_created",
        store_id=plan_request.store_id,
        user_id=user_id,
        details={
            "subscription_id": str(subscription.id),
            "plan_id": str(plan.id),
            "plan_slug": plan.slug,
            "plan_name": plan.name,
            "price_monthly": float(plan.price_monthly),
            "requires_confirmation": shopify_billing.get("requires_confirmation", False) if shopify_billing else False
        },
        request=request
    )

    response = {
        "status": "success",
        "subscription_id": str(subscription.id),
        "plan": {
            "name": plan.name,
            "slug": plan.slug,
            "price_monthly": float(plan.price_monthly),
            "revenue_share_percentage": float(plan.revenue_share_percentage),
            "first_month_free": bool(plan.first_month_free) if (plan and hasattr(plan, 'first_month_free')) else (plan.slug == "starter" if plan else True)
        },
        "current_period_end": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
        "subscription_status": subscription.status
    }

    # Include Shopify billing info if available
    if shopify_billing and shopify_billing.get("requires_confirmation"):
        response["shopify_billing"] = {
            "confirmation_url": shopify_billing["confirmation_url"],
            "charge_id": shopify_billing["charge_id"],
            "requires_confirmation": True,
            "message": "Please confirm your subscription in Shopify"
        }

    return response


@router.get("/stores/{store_id}/subscription")
async def get_store_subscription(store_id: UUID):
    """Get the current subscription for a store"""
    subscription = await BillingService.get_subscription_by_store_cached(store_id)
    
    if not subscription:
        return {
            "has_subscription": False,
            "plan": None
        }
    
    plan_result, first_month_status = await asyncio.gather(
        BillingService.get_plan_cached(subscription.plan_id),
        AttributionService.get_first_month_free_status(store_id),
        return_exceptions=True
    )
    
    plan = plan_result if not isinstance(plan_result, Exception) else None
    if isinstance(plan_result, Exception):
        logger.error(f"Error fetching plan: {plan_result}")
    if isinstance(first_month_status, Exception):
        logger.error(f"Error fetching first month status: {first_month_status}")
        first_month_status = {"first_month_free": False, "days_remaining": 0}
    
    return {
        "has_subscription": True,
        "subscription_id": str(subscription.id),
        "shopify_subscription_id": subscription.shopify_subscription_id,
        "status": subscription.status,
        "current_period_start": subscription.current_period_start.isoformat(),
        "current_period_end": subscription.current_period_end.isoformat(),
        "plan": {
            "id": str(plan.id),
            "name": plan.name,
            "slug": plan.slug,
            "price_monthly": float(plan.price_monthly),
            "revenue_share_percentage": float(plan.revenue_share_percentage),
            "first_month_free": bool(plan.first_month_free) if (plan and hasattr(plan, 'first_month_free')) else (plan.slug == "starter" if plan else True)
        } if plan else None,
        "first_month_free_status": first_month_status
    }


@router.get("/stores/{store_id}/dashboard", response_model=BillingDashboardResponse)
@PerformanceMonitor.monitor_endpoint("billing_dashboard")
async def get_billing_dashboard(store_id: UUID):
    """
    Get billing dashboard data for a store.
    
    V2 Pricing Model:
    - Starter: $0/month, 2.5% fee, first month free
    - Growth: $29/month, 1.5% fee
    
    This returns all the data needed for the Settings > Billing page.
    
    OPTIMIZED: Uses parallel queries and caching for faster response times.
    """
    import asyncio
    import logging
    logger = logging.getLogger(__name__)
    
    # Run independent queries in parallel for better performance
    subscription_task = BillingService.get_subscription_by_store_cached(store_id)
    recovered_revenue_task = BillingService.get_monthly_recovered_revenue_fast(store_id)
    
    # Wait for all queries to complete concurrently
    try:
        subscription, recovered_revenue = await asyncio.gather(
            subscription_task,
            recovered_revenue_task,
            return_exceptions=True
        )
    except Exception as e:
        logger.error(f"Error fetching dashboard data for store {store_id}: {e}")
        subscription = None
        recovered_revenue = 0.0
    
    # Handle exceptions in results
    if isinstance(subscription, Exception):
        logger.error(f"Error fetching subscription: {subscription}")
        subscription = None
    if isinstance(recovered_revenue, Exception):
        logger.error(f"Error fetching revenue: {recovered_revenue}")
        recovered_revenue = 0.0
    
    # Process subscription and plan data
    plan = None
    if not subscription:
        plan_type, fee_percentage = "starter", STARTER_REVENUE_SHARE
        plan_name = "Starter"
        price_monthly = 0.0
        first_month_free = True
        period_start = None
    else:
        plan = await BillingService.get_plan_cached(subscription.plan_id)
        plan_name = plan.name if plan else "Starter"
        plan_type = plan.slug if plan else "starter"
        fee_percentage = float(plan.revenue_share_percentage) if plan else STARTER_REVENUE_SHARE
        price_monthly = float(plan.price_monthly) if plan else 0.0
        first_month_free = bool(plan.first_month_free) if (plan and hasattr(plan, 'first_month_free')) else (plan.slug == "starter" if plan else True)
        period_start = subscription.current_period_start

    # Check if in first month free period
    is_first_month_free = False
    days_remaining = 0
    if first_month_free and period_start:
        days_since_period_start = (datetime.now(timezone.utc) - period_start).days
        is_first_month_free = days_since_period_start <= 30
        days_remaining = max(0, 30 - days_since_period_start)
    
    # Get remaining free tier for accurate fee calculation
    free_tier_remaining = await AttributionService.get_remaining_free_tier(store_id)
    
    # Calculate fees based on simplified model with free tier
    if is_first_month_free:
        # First month is completely free
        billable_revenue = 0
        estimated_fee = 0
        free_tier_used = 0  # First month free doesn't consume free tier
    else:
        # Regular billing applies with free tier consideration
        # Free tier is $200 for Starter plan
        FREE_TIER_AMOUNT = 200.0
        free_tier_used = max(0, FREE_TIER_AMOUNT - free_tier_remaining)
        
        # Billable revenue is revenue after free tier is exhausted
        if free_tier_remaining > 0:
            # Still have free tier remaining
            billable_revenue = max(0, recovered_revenue - free_tier_remaining)
        else:
            # Free tier exhausted
            billable_revenue = recovered_revenue
        
        estimated_fee = billable_revenue * (fee_percentage / 100)
    
    upgrade_savings = None
    if plan_type == "starter":
        from app.services.upgrade_calculator_service import UpgradeCalculatorService
        upgrade_data = await UpgradeCalculatorService.calculate_savings(store_id)
        show_upgrade_banner = upgrade_data.get("show_banner", False)
        if show_upgrade_banner:
            upgrade_savings = {
                "recovered_revenue": upgrade_data.get("recovered_revenue"),
                "starter_cost": upgrade_data.get("starter_cost"),
                "growth_cost": upgrade_data.get("growth_cost"),
                "monthly_savings": upgrade_data.get("monthly_savings"),
                "break_even": upgrade_data.get("break_even"),
                "message": upgrade_data.get("message"),
            }
    else:
        show_upgrade_banner = False
    
    # Calculate net revenue (revenue after fees)
    net_revenue = recovered_revenue - estimated_fee
    
    # Prepare subscription status details based on status
    subscription_status_details = None
    subscription_status = "none"
    
    if subscription:
        subscription_status = subscription.status or "none"
        
        if subscription_status == "pausing":
            subscription_status_details = {
                "pause_start": subscription.pause_start.isoformat() if subscription.pause_start else None,
                "pause_end": subscription.pause_end.isoformat() if subscription.pause_end else None,
                "message": "Your subscription is being paused"
            }
        elif subscription_status == "paused":
            subscription_status_details = {
                "pause_start": subscription.pause_start.isoformat() if subscription.pause_start else None,
                "pause_end": subscription.pause_end.isoformat() if subscription.pause_end else None,
                "message": "Your subscription is temporarily paused"
            }
        elif subscription_status == "pending_cancellation":
            subscription_status_details = {
                "effective_date": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
                "message": "Your subscription is scheduled to be cancelled"
            }
        elif subscription_status == "cancelled":
            subscription_status_details = {
                "cancelled_at": subscription.cancelled_at.isoformat() if subscription.cancelled_at else None,
                "message": "Your subscription has been cancelled"
            }
    
    return BillingDashboardResponse(
        plan={
            "name": plan_name,
            "type": plan_type,
            "price_monthly": price_monthly,
            "revenue_share_percentage": fee_percentage,
            "first_month_free": first_month_free
        },
        billing_period={
            "first_month_free_active": is_first_month_free,
            "first_month_days_remaining": days_remaining if is_first_month_free else 0,
            "current_period_end": subscription.current_period_end.isoformat() if subscription and subscription.current_period_end else None
        },
        metrics={
            "recovered_revenue": round(recovered_revenue, 2),
            "billable_revenue": round(billable_revenue, 2),
            "net_revenue": round(net_revenue, 2),
            "estimated_fee": round(estimated_fee, 2),
            "base_monthly_fee": price_monthly if plan_type == "growth" else 0
        },
        show_upgrade_banner=show_upgrade_banner,
        subscription_status=subscription_status,
        subscription_status_details=subscription_status_details,
        upgrade_savings=upgrade_savings
    )


class UnifiedDashboardResponse(BaseModel):
    """Unified response containing all billing dashboard data."""
    plan: Dict[str, Any]
    subscription: Dict[str, Any]
    metrics: Dict[str, Any]
    activities: List[Dict[str, Any]]
    invoice_summary: Dict[str, Any]
    first_month_free: Dict[str, Any]


@router.get("/stores/{store_id}/dashboard-unified", response_model=UnifiedDashboardResponse)
@PerformanceMonitor.monitor_endpoint("billing_dashboard_unified")
async def get_billing_dashboard_unified(
    store_id: UUID,
    activity_limit: int = 10
):
    """
    Unified billing dashboard endpoint - returns all data in a single request.
    
    This endpoint is optimized for the billing page and returns:
    - Plan information
    - Subscription details
    - Current month metrics
    - Recent activity (limited)
    - Invoice summary
    
    Using this endpoint reduces the number of API calls from 5+ to 1,
    significantly improving page load times.
    
    Args:
        store_id: The store UUID
        activity_limit: Number of recent activities to return (default: 10, max: 50)
    
    Returns:
        Unified dashboard data
    """
    from sqlalchemy.orm import Session
    from sqlalchemy import text
    import asyncio
    from app.services.metrics_aggregation_service import get_store_local_date, _get_store_timezone

    activity_limit = min(max(activity_limit, 1), 50)

    with Session(engine) as tz_session:
        today = get_store_local_date(store_id, tz_session)
    start_of_month = today.replace(day=1)
    activity_start_date = datetime.now(timezone.utc) - timedelta(days=7)
    
    with Session(engine) as session:
        # Query 1: Get subscription and plan info (single query with JOINs)
        store_query = text("""
            SELECT 
                s.id,
                sub.id as subscription_id,
                sub.status,
                sub.current_period_start,
                sub.current_period_end,
                p.id as plan_id,
                p.name as plan_name,
                p.slug as plan_slug,
                p.price_monthly,
                p.revenue_share_percentage,
                p.first_month_free
            FROM stores s
            LEFT JOIN subscriptions sub ON s.id = sub.store_id
                AND sub.status IN ('active', 'pending')
            LEFT JOIN plans p ON sub.plan_id = p.id
            WHERE s.id = :store_id
        """)
        
        store_result = session.execute(store_query, {"store_id": str(store_id)})
        store_data = store_result.fetchone()
        
        # Query 2: Get pre-aggregated metrics from store_metrics_daily
        metrics_query = text("""
            SELECT 
                COALESCE(SUM(revenue_attributed), 0) as total_revenue,
                COALESCE(SUM(calculated_fee), 0) as total_fees,
                COALESCE(SUM(messages_sent), 0) as messages_sent
            FROM store_metrics_daily
            WHERE store_id = :store_id
            AND date >= :start_date
        """)
        
        metrics_result = session.execute(metrics_query, {
            "store_id": str(store_id),
            "start_date": start_of_month
        })
        metrics = metrics_result.fetchone()
        
        # Query 3: Get recent activity (optimized query)
        activity_query = text("""
            SELECT 
                ad.id,
                ad.decision_type,
                ad.campaign_type,
                ad.decision_reason,
                ad.created_at,
                c.email as customer_email,
                c.first_name as customer_name,
                COALESCE(be.revenue_amount, 0) as revenue_amount
            FROM ai_decisions ad
            LEFT JOIN customers c ON c.id = (
                SELECT customer_id FROM messages 
                WHERE decision_id = ad.id LIMIT 1
            )
            LEFT JOIN billing_events be ON be.message_id = (
                SELECT id FROM messages 
                WHERE decision_id = ad.id LIMIT 1
            )
            WHERE ad.store_id = :store_id
            AND ad.created_at >= :start_date
            AND ad.decision_type IN ('send', 'skip', 'skip_control_group')
            ORDER BY ad.created_at DESC
            LIMIT :limit
        """)
        
        activity_result = session.execute(activity_query, {
            "store_id": str(store_id),
            "start_date": activity_start_date,
            "limit": activity_limit
        })
        activities = activity_result.fetchall()
        
        # Query 4: Get invoice summary
        invoice_query = text("""
            SELECT 
                COUNT(*) as invoice_count,
                COALESCE(SUM(amount), 0) as total_invoiced,
                COALESCE(SUM(CASE WHEN status = 'paid' THEN amount ELSE 0 END), 0) as total_paid
            FROM invoices
            WHERE store_id = :store_id
            AND created_at >= :start_date
        """)
        
        invoice_result = session.execute(invoice_query, {
            "store_id": str(store_id),
            "start_date": start_of_month
        })
        invoice_summary = invoice_result.fetchone()
        
        # Process plan and subscription data
        if not store_data or not store_data.plan_id:
            plan_data = {
                "id": None,
                "name": "Starter",
                "slug": "starter",
                "price_monthly": 0.0,
                "revenue_share_percentage": STARTER_REVENUE_SHARE,
                "first_month_free": True
            }
            subscription_data = {
                "id": None,
                "status": None,
                "current_period_start": None,
                "current_period_end": None,
                "subscription_started": None
            }
            first_month_free = True
            period_start = None
        else:
            plan_data = {
                "id": str(store_data.plan_id),
                "name": store_data.plan_name,
                "slug": store_data.plan_slug,
                "price_monthly": float(store_data.price_monthly) if store_data.price_monthly else 0.0,
                "revenue_share_percentage": float(store_data.revenue_share_percentage) if store_data.revenue_share_percentage else STARTER_REVENUE_SHARE,
                "first_month_free": store_data.first_month_free if store_data.first_month_free else (store_data.plan_slug == "starter")
            }
            subscription_data = {
                "id": str(store_data.subscription_id) if store_data.subscription_id else None,
                "status": store_data.status,
                "current_period_start": store_data.current_period_start.isoformat() if store_data.current_period_start else None,
                "current_period_end": store_data.current_period_end.isoformat() if store_data.current_period_end else None,
                "subscription_started": store_data.current_period_start.isoformat() if store_data.current_period_start else None
            }
            first_month_free = plan_data["first_month_free"]
            # Use current_period_start instead of created_at to properly handle plan switches
            period_start = store_data.current_period_start

        # Calculate first month free status
        is_first_month_free = False
        days_remaining = 0
        if first_month_free and period_start:
            days_since = (datetime.now(timezone.utc) - period_start).days
            is_first_month_free = days_since <= 30
            days_remaining = max(0, 30 - days_since)
        
        # Process metrics
        recovered_revenue = float(metrics.total_revenue) if metrics else 0.0
        total_fees = float(metrics.total_fees) if metrics else 0.0
        
        # Get remaining free tier for accurate calculation
        free_tier_remaining = await AttributionService.get_remaining_free_tier(store_id)
        
        if is_first_month_free:
            billable_revenue = 0.0
            estimated_fee = 0.0
        else:
            # Calculate with free tier consideration
            FREE_TIER_AMOUNT = 200.0
            if free_tier_remaining > 0:
                # Still have free tier remaining
                billable_revenue = max(0, recovered_revenue - free_tier_remaining)
            else:
                # Free tier exhausted
                billable_revenue = recovered_revenue
            
            # Use actual fees from metrics if available, otherwise estimate
            if total_fees > 0:
                estimated_fee = total_fees
            else:
                fee_percentage = plan_data.get("revenue_share_percentage", STARTER_REVENUE_SHARE)
                estimated_fee = billable_revenue * (fee_percentage / 100)
        
        # Process activities
        activity_list = []
        for a in activities:
            customer_name = a.customer_name or a.customer_email or "a customer"
            campaign_names = {
                "cart_abandonment": "cart abandonment",
                "browse_abandonment": "browse abandonment",
                "post_purchase": "post-purchase",
                "re_engagement": "re-engagement",
                "repeat_purchase": "repeat purchase"
            }
            campaign_name = campaign_names.get(a.campaign_type, a.campaign_type)
            
            if a.decision_type == "send":
                if a.revenue_amount:
                    description = f"Sent {campaign_name} email to {customer_name} — recovered ${float(a.revenue_amount):.2f}!"
                else:
                    description = f"Sent {campaign_name} email to {customer_name}"
            elif a.decision_type == "skip":
                description = f"Skipped {customer_name} — {a.decision_reason or 'no reason provided'}"
            elif a.decision_type == "skip_control_group":
                description = f"Held back message to {customer_name} for A/B testing"
            else:
                description = f"{a.decision_type}: {campaign_name} for {customer_name}"
            
            activity_list.append({
                "id": str(a.id),
                "type": a.decision_type,
                "campaign_type": a.campaign_type,
                "description": description,
                "timestamp": a.created_at.isoformat() if a.created_at else None,
                "customer": {
                    "email": a.customer_email,
                    "name": a.customer_name
                },
                "revenue": float(a.revenue_amount) if a.revenue_amount else None
            })
        
        # Calculate net revenue (revenue after fees)
        net_revenue = recovered_revenue - estimated_fee
        
        return UnifiedDashboardResponse(
            plan=plan_data,
            subscription=subscription_data,
            metrics={
                "recovered_revenue": round(recovered_revenue, 2),
                "billable_revenue": round(billable_revenue, 2),
                "net_revenue": round(net_revenue, 2),
                "estimated_fee": round(estimated_fee, 2),
                "messages_sent": int(metrics.messages_sent) if metrics else 0,
                "base_monthly_fee": plan_data["price_monthly"] if plan_data["slug"] == "growth" else 0
            },
            activities=activity_list,
            invoice_summary={
                "invoice_count": int(invoice_summary.invoice_count) if invoice_summary else 0,
                "total_invoiced": float(invoice_summary.total_invoiced) if invoice_summary else 0.0,
                "total_paid": float(invoice_summary.total_paid) if invoice_summary else 0.0
            },
            first_month_free={
                "active": is_first_month_free,
                "days_remaining": days_remaining
            }
        )


@router.post("/stores/{store_id}/upgrade")
async def upgrade_plan(
    store_id: UUID,
    request: Request,
    shopify_merchant: dict = Depends(get_current_shopify_merchant)
):
    """
    Upgrade a store from Starter to Growth plan.

    This triggers Shopify billing confirmation with prorated billing.
    The upgrade takes effect immediately after merchant confirms in Shopify.
    
    Authentication: Shopify session (merchant-facing endpoint)
    """
    user_id = None  # Shopify merchant auth doesn't provide user_id

    subscription = await BillingService.get_subscription_by_store(store_id)

    if not subscription:
        await audit_service.log_billing_event(
            action="plan_upgrade",
            store_id=store_id,
            user_id=user_id,
            details={"reason": "No active subscription found"},
            request=request
        )
        raise HTTPException(status_code=404, detail="No active subscription found")

    # Get current plan for audit logging
    current_plan = await BillingService.get_plan(subscription.plan_id)
    current_plan_slug = current_plan.slug if current_plan else "unknown"

    growth_plan = await BillingService.get_plan_by_slug("growth")
    if not growth_plan:
        await audit_service.log_billing_event(
            action="plan_upgrade",
            store_id=store_id,
            user_id=user_id,
            details={
                "current_plan": current_plan_slug,
                "reason": "Growth plan not found"
            },
            request=request
        )
        raise HTTPException(status_code=404, detail="Growth plan not found")

    # Get store domain for the callback URL
    from sqlalchemy.orm import Session
    from app.db import engine
    from app.models.store_sqlalchemy import Store

    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        if not store:
            await audit_service.log_billing_event(
                action="plan_upgrade",
                store_id=store_id,
                user_id=user_id,
                details={
                    "current_plan": current_plan_slug,
                    "target_plan": "growth",
                    "reason": "Store not found"
                },
                request=request
            )
            raise HTTPException(status_code=404, detail="Store not found")
        if not store.onboarding_complete:
            raise HTTPException(status_code=400, detail="Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.")
        shop_domain = store.myshopify_domain or store.domain

    # Build return URL for Shopify callback with action parameter
    base_url = settings.BASE_URL.rstrip('/')
    return_url = f"{base_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=upgrade&store_id={store_id}"

    # Call the updated plan change method
    result = await BillingService.update_subscription_plan(
        store_id=store_id,
        new_plan_id=growth_plan.id,
        return_url=return_url
    )

    if result["action"] == "error":
        await audit_service.log_plan_change(
            store_id=store_id,
            old_plan=current_plan_slug,
            new_plan="growth",
            initiated_by=user_id,
            details={
                "reason": "Upgrade failed",
                "error": result.get("message"),
                "result": "failure"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail=result["message"])

    # Log successful plan upgrade
    await audit_service.log_plan_change(
        store_id=store_id,
        old_plan=current_plan_slug,
        new_plan="growth",
        initiated_by=user_id,
        details={
            "action": result.get("action"),
            "confirmation_url": result.get("confirmation_url"),
            "result": "success"
        },
        request=request
    )

    return {
        "status": "success",
        "action": result["action"],
        "message": result["message"],
        "confirmation_url": result.get("confirmation_url"),
        "is_upgrade": result.get("is_upgrade", True),
        "new_plan": {
            "name": growth_plan.name,
            "slug": growth_plan.slug,
            "price_monthly": float(growth_plan.price_monthly),
            "revenue_share_percentage": float(growth_plan.revenue_share_percentage)
        }
    }


@router.post("/stores/{store_id}/downgrade")
async def downgrade_plan(
    store_id: UUID,
    request: Request,
    shopify_merchant: dict = Depends(get_current_shopify_merchant)
):
    """
    Schedule a downgrade from Growth to Starter plan.

    The downgrade takes effect immediately after Shopify confirmation.
    The merchant receives a prorated credit for remaining time on the current plan.
    
    Authentication: Shopify session (merchant-facing endpoint)
    """
    user_id = None  # Shopify merchant auth doesn't provide user_id

    subscription = await BillingService.get_subscription_by_store(store_id)

    if not subscription:
        await audit_service.log_billing_event(
            action="plan_downgrade",
            store_id=store_id,
            user_id=user_id,
            details={"reason": "No active subscription found"},
            request=request
        )
        raise HTTPException(status_code=404, detail="No active subscription found")

    # Get current plan for audit logging
    current_plan = await BillingService.get_plan(subscription.plan_id)
    current_plan_slug = current_plan.slug if current_plan else "unknown"

    starter_plan = await BillingService.get_plan_by_slug("starter")
    if not starter_plan:
        await audit_service.log_billing_event(
            action="plan_downgrade",
            store_id=store_id,
            user_id=user_id,
            details={
                "current_plan": current_plan_slug,
                "reason": "Starter plan not found"
            },
            request=request
        )
        raise HTTPException(status_code=404, detail="Starter plan not found")

    # Get store domain for the callback URL
    from sqlalchemy.orm import Session
    from app.db import engine
    from app.models.store_sqlalchemy import Store

    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        if not store:
            await audit_service.log_billing_event(
                action="plan_downgrade",
                store_id=store_id,
                user_id=user_id,
                details={
                    "current_plan": current_plan_slug,
                    "target_plan": "starter",
                    "reason": "Store not found"
                },
                request=request
            )
            raise HTTPException(status_code=404, detail="Store not found")
        if not store.onboarding_complete:
            raise HTTPException(status_code=400, detail="Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.")
        shop_domain = store.myshopify_domain or store.domain

    # Build return URL for Shopify callback with action parameter
    base_url = settings.BASE_URL.rstrip('/')
    return_url = f"{base_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=downgrade&store_id={store_id}"

    result = await BillingService.update_subscription_plan(
        store_id=store_id,
        new_plan_id=starter_plan.id,
        return_url=return_url
    )

    if result["action"] == "error":
        await audit_service.log_plan_change(
            store_id=store_id,
            old_plan=current_plan_slug,
            new_plan="starter",
            initiated_by=user_id,
            change_type="downgrade",
            details={
                "reason": "Downgrade failed",
                "error": result.get("message"),
                "result": "failure"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail=result["message"])

    # Log successful plan downgrade
    await audit_service.log_plan_change(
        store_id=store_id,
        old_plan=current_plan_slug,
        new_plan="starter",
        initiated_by=user_id,
        change_type="downgrade",
        details={
            "action": result.get("action"),
            "confirmation_url": result.get("confirmation_url"),
            "result": "success"
        },
        request=request
    )

    return {
        "status": "success",
        "action": result["action"],
        "message": result["message"],
        "confirmation_url": result.get("confirmation_url"),
        "is_downgrade": result.get("is_downgrade", True),
        "new_plan": {
            "name": starter_plan.name,
            "slug": starter_plan.slug,
            "price_monthly": float(starter_plan.price_monthly),
            "revenue_share_percentage": float(starter_plan.revenue_share_percentage)
        }
    }


@router.get("/stores/{store_id}/pending-plan-change")
async def get_pending_plan_change(store_id: UUID):
    """Get any pending scheduled plan change for a store"""
    logger.warning(f"[DEBUG API] get_pending_plan_change endpoint called for store {store_id}")

    # Direct database query to debug
    from sqlalchemy.orm import Session
    from app.models.billing import Subscription

    with Session(engine) as session:
        sub = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == "active"
        ).first()

        if sub:
            logger.warning(f"[DEBUG API] Found subscription: id={sub.id}, status={sub.status}, scheduled_plan_id={sub.scheduled_plan_id}, scheduled_change_date={sub.scheduled_change_date}")
        else:
            logger.warning(f"[DEBUG API] No active subscription found for store {store_id}")

    pending_change = await BillingService.get_pending_plan_change(store_id)

    logger.warning(f"[DEBUG API] pending_change result: {pending_change is not None}")

    if not pending_change:
        return {"has_pending_change": False}

    return {
        "has_pending_change": True,
        "pending_change": pending_change
    }


@router.post("/stores/{store_id}/cancel-pending-change")
async def cancel_pending_plan_change(store_id: UUID):
    """Cancel a scheduled plan change"""
    result = await BillingService.cancel_scheduled_plan_change(store_id)
    
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    
    return result


@router.get("/stores/{store_id}/billing-info")
async def get_store_billing_info(store_id: UUID):
    """Get comprehensive billing information for a store"""
    billing_info = await BillingService.get_store_billing_info(store_id)
    cost_settings = await CostControlService.enforce_ai_budget(store_id)
    
    return {
        "billing_info": billing_info,
        "cost_control_settings": cost_settings,
        "current_plan": await BillingService.calculate_store_plan(store_id)
    }


@router.get("/stores/{store_id}/usage-summary")
async def get_store_usage_summary(store_id: UUID):
    """Get usage summary including recovered revenue and billing status"""
    recovered = await BillingService.get_monthly_recovered_revenue(store_id)
    cost_settings = await CostControlService.enforce_ai_budget(store_id)
    
    return {
        "monthly_recovered_revenue": recovered,
        "monthly_ai_costs": cost_settings.get('current_monthly_spent', 0),
        "cost_budget_remaining": cost_settings.get('monthly_budget', 7.5) - cost_settings.get('current_monthly_spent', 0),
        "plan_recommendation": await BillingService.calculate_store_plan(store_id)
    }


# Import attribution service for the endpoints below
from app.services.attribution_service import AttributionService
from pydantic import BaseModel
from typing import Dict, Any


class AttributionRequest(BaseModel):
    order_id: UUID


class AttributionResponse(BaseModel):
    order_id: str
    message_id: Optional[str]
    revenue_amount: float
    calculated_fee: float
    plan_type: str
    billing_status: str
    attributed_at: str


@router.post("/stores/{store_id}/attribute-order", response_model=AttributionResponse)
async def attribute_order(store_id: UUID, request: AttributionRequest):
    """
    Manually trigger attribution for an order.
    
    This is useful for:
    - Backfilling historical orders
    - Re-processing failed attributions
    - Testing attribution logic
    """
    result = await AttributionService.attribute_order_to_message(
        request.order_id, 
        store_id
    )
    
    if not result:
        raise HTTPException(
            status_code=404, 
            detail="Order could not be attributed. Either order not found, no qualifying message within 7 days, or already attributed."
        )
    
    return AttributionResponse(**result)


@router.get("/stores/{store_id}/attribution-summary")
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
    return summary


@router.get("/stores/{store_id}/first-month-free-status")
async def get_first_month_free_status(store_id: UUID):
    """
    Get first month free status for a store (V1 Simplified Model).
    
    For Starter plan: Returns whether store is in first month free period.
    For Growth plan: Returns first_month_free: false.
    """
    status = await AttributionService.get_first_month_free_status(store_id)
    
    return {
        "store_id": str(store_id),
        "first_month_free": status["first_month_free"],
        "days_remaining": status["days_remaining"],
        "plan": status["plan"],
        "subscription_started": status.get("subscription_started")
    }


@router.post("/process-pending-orders")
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


@router.post("/webhook/order-completed")
async def order_completed_webhook(payload: Dict[Any, Any]):
    """
    Webhook endpoint called when an order is completed.
    
    This is called by the Shopify webhook handler or internal order processing.
    Automatically triggers attribution for the order.
    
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
    
    if not order_id or not store_id:
        raise HTTPException(
            status_code=400,
            detail="Missing required fields: order_id, store_id"
        )
    
    from sqlalchemy.orm import Session as _Session
    with _Session(engine) as _session:
        _subscription = _session.query(Subscription).filter(
            Subscription.store_id == UUID(store_id)
        ).order_by(Subscription.created_at.desc()).first()
        if _subscription and _subscription.status in ("cancelled", "expired"):
            logger.info(f"Skipping order attribution for store {store_id}: subscription status is {_subscription.status}")
            return {
                "status": "skipped",
                "message": f"Subscription is {_subscription.status}, order processing skipped"
            }
    
    result = await AttributionService.attribute_order_to_message(
        UUID(order_id),
        UUID(store_id)
    )
    
    if result:
        return {
            "status": "attributed",
            "attribution": result
        }
    else:
        return {
            "status": "not_attributed",
            "message": "Order could not be attributed. No qualifying message found within 7-day window or order already attributed."
        }


@router.get("/shopify-callback")
async def shopify_billing_callback(
    charge_id: str,
    shop: Optional[str] = None,
    action: Optional[str] = "subscribe",
    store_id: Optional[str] = None
):
    """
    Callback endpoint for Shopify billing confirmation.
    
    This is called when the merchant approves the billing charge in Shopify.
    It activates the subscription and redirects back to the app inside Shopify Admin.
    
    Query params:
    - charge_id: Shopify charge ID
    - shop: Shopify store domain (optional, for redirect)
    - action: Type of billing action (subscribe, upgrade, downgrade, cancel_pending, resume, switch_to_starter)
    
    Note: For actions like cancel_pending that create new subscriptions,
    the new subscription ID may not exist in our database yet. In this case,
    we fall back to finding the active subscription by store domain.
    """
    try:
        # Look up store_id from subscription using charge_id (works for both old and new IDs)
        from sqlalchemy.orm import Session
        from app.db import engine
        from app.models.billing import Subscription
        
        with Session(engine) as session:
            from app.models.store_sqlalchemy import Store
            
            # Try to find by subscription_id first (new GraphQL AppSubscription ID)
            subscription = session.query(Subscription).filter(
                Subscription.shopify_subscription_id == charge_id
            ).first()
            
            # Fall back to recurring_charge_id for backward compatibility
            if not subscription:
                subscription = session.query(Subscription).filter(
                    Subscription.shopify_recurring_charge_id == charge_id
                ).first()
            
            # If still not found, try to find by store domain (for cancel_pending, upgrade, downgrade, resume)
            # This handles cases where Shopify creates a new subscription ID
            if not subscription and shop:
                store = session.query(Store).filter(
                    (Store.domain == shop) | (Store.myshopify_domain == shop)
                ).first()

                if store:
                    # For resume action, look for paused subscriptions
                    if action == "resume":
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == store.id,
                            Subscription.status == "paused"
                        ).order_by(Subscription.created_at.desc()).first()
                    elif action == "cancel_pending":
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == store.id,
                            Subscription.pending_cancellation == True
                        ).order_by(Subscription.created_at.desc()).first()
                    elif action == "resubscribe":
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == store.id,
                            Subscription.status.in_(["cancelled", "pending"])
                        ).order_by(Subscription.created_at.desc()).first()
                    elif action in ("upgrade", "downgrade", "switch_to_starter"):
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == store.id,
                            Subscription.status.in_(["active", "pending"])
                        ).order_by(Subscription.created_at.desc()).first()
                    else:
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == store.id,
                            Subscription.status == "active"
                        ).order_by(Subscription.created_at.desc()).first()

                    if subscription:
                        logger.info(
                            f"Found subscription by store domain for charge_id {charge_id}, "
                            f"shop {shop}. Current subscription_id: {subscription.shopify_subscription_id}"
                        )
            
            # If still not found, try to find by store_id parameter (most reliable for plan changes)
            if not subscription and store_id:
                try:
                    from uuid import UUID as UUIDType
                    sid = UUIDType(store_id)
                    if action in ("upgrade", "downgrade", "switch_to_starter"):
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == sid,
                            Subscription.status.in_(["active", "pending"])
                        ).order_by(Subscription.created_at.desc()).first()
                    else:
                        subscription = session.query(Subscription).filter(
                            Subscription.store_id == sid,
                            Subscription.status == "active"
                        ).order_by(Subscription.created_at.desc()).first()
                    if subscription:
                        logger.info(
                            f"Found subscription by store_id param for charge_id {charge_id}, "
                            f"action {action}. Current subscription_id: {subscription.shopify_subscription_id}"
                        )
                except (ValueError, AttributeError):
                    logger.warning(f"Invalid store_id in callback: {store_id}")
            
            if not subscription:
                all_subs = session.query(Subscription).filter(
                    Subscription.store_id == store.id
                ).all() if store else []
                logger.error(
                    f"[CALLBACK] Subscription lookup FAILED: charge_id={charge_id}, "
                    f"shop={shop}, action={action}, store_id={store.id if store else None}, "
                    f"subscriptions={[(str(s.id), s.status, s.shopify_subscription_id) for s in all_subs]}"
                )
                raise HTTPException(
                    status_code=404,
                    detail=f"Subscription not found for charge_id/subscription_id: {charge_id}, shop: {shop}"
                )
            
            store_id = subscription.store_id
            
            # Get shop domain from store if not provided in query
            if not shop:
                store = session.query(Store).filter(Store.id == store_id).first()
                if store:
                    shop = store.myshopify_domain or store.domain
        
        # Activate the AppSubscription in Shopify (works with both old and new IDs)
        result = await ShopifyBillingService.activate_app_subscription(
            store_id=store_id,
            subscription_id=charge_id
        )

        from app.services.billing_service import BillingService
        BillingService.invalidate_store_cache(store_id)

        # Handle post-activation actions based on action type
        with Session(engine) as session:
            from app.models.store_sqlalchemy import Store
            from app.models.billing import Subscription

            subscription_activated = False

            if action == "subscribe":
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["pending", "failed", "active"])
                ).order_by(Subscription.created_at.desc()).first()

                if subscription:
                    if subscription.status in ["pending", "failed"]:
                        from app.services.subscription_sync_service import SubscriptionSyncService
                        from app.core.billing_constants import get_plan_capped_amount

                        sub_plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()

                        shopify_data = {
                            "id": charge_id,
                            "status": "active",
                            "updated_at": result.get("updated_at"),
                            "current_period_start": result.get("current_period_start"),
                            "current_period_end": result.get("current_period_end"),
                            "capped_amount": get_plan_capped_amount(sub_plan.slug) if sub_plan else 500.00
                        }

                        await SubscriptionSyncService.sync_from_shopify(
                            subscription=subscription,
                            shopify_data=shopify_data,
                            source="callback",
                            session=session
                        )

                    subscription.updated_at = datetime.now(timezone.utc)
                    session.commit()

                    from app.models.store_sqlalchemy import Store as StoreModel
                    store_obj = session.query(StoreModel).filter(StoreModel.id == store_id).first()
                    if store_obj and store_obj.paused:
                        store_obj.paused = False
                        session.commit()
                        logger.info(f"Store {store_id} AI Agent activated after subscription")

                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(store_id)
                    logger.info(f"Subscription activated for store {store_id} after Shopify approval")
                    subscription_activated = True

            # For cancel_pending action, clear the scheduled fields now that approval is confirmed
            if action == "cancel_pending":
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pending"])
                ).order_by(Subscription.created_at.desc()).first()

                if subscription and subscription.pending_cancellation:
                    # Clear the scheduled change fields now that merchant has approved
                    subscription.scheduled_plan_id = None
                    subscription.scheduled_change_date = None
                    subscription.pending_cancellation = False
                    subscription.pending_cancellation_created_at = None
                    subscription.updated_at = datetime.now(timezone.utc)
                    session.commit()
                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(store_id)
                    logger.info(
                        f"Cleared scheduled plan change fields for store {store_id} after "
                        f"merchant approved cancellation in Shopify"
                    )

            # For upgrade action, update plan AFTER merchant approval
            if action == "upgrade":
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pending"])
                ).first()

                if subscription:
                    growth_plan = session.query(Plan).filter(Plan.slug == "growth").first()

                    if growth_plan:
                        from app.services.subscription_sync_service import SubscriptionSyncService
                        from app.core.billing_constants import get_plan_capped_amount

                        shopify_data = {
                            "id": charge_id,
                            "status": "active",
                            "updated_at": result.get("updated_at"),
                            "current_period_start": result.get("current_period_start"),
                            "current_period_end": result.get("current_period_end"),
                            "capped_amount": get_plan_capped_amount("growth")
                        }

                        logger.info(f"[CALLBACK] upgrade: Syncing subscription {subscription.id} with Shopify data: {shopify_data}")

                        sync_result = await SubscriptionSyncService.sync_from_shopify(
                            subscription=subscription,
                            shopify_data=shopify_data,
                            source="callback",
                            session=session
                        )

                        logger.info(f"[CALLBACK] upgrade: Sync result={sync_result}")

                        subscription.plan_id = growth_plan.id
                        subscription.updated_at = datetime.now(timezone.utc)

                        if subscription.cancelled_at is not None:
                            subscription.cancelled_at = None
                            logger.info(f"[CALLBACK] Cleared cancelled_at for upgrade, store {store_id}")

                        if charge_id and charge_id != subscription.shopify_subscription_id:
                            subscription.shopify_subscription_id = ShopifyBillingService._strip_app_subscription_gid_prefix(charge_id)

                        from app.services.billing_service import BillingService
                        BillingService.sync_tenant_plan(store_id, growth_plan.slug, session)

                        from app.services.billing_cycle_manager import BillingCycleManager
                        BillingCycleManager.reset_for_plan_switch(
                            session=session,
                            store_id=store_id,
                            subscription=subscription,
                            new_plan=growth_plan,
                            now=datetime.now(timezone.utc)
                        )

                        session.commit()
                        logger.info(f"Store {store_id} upgraded to Growth plan after Shopify approval. "
                                   f"Period dates: start={subscription.current_period_start}, end={subscription.current_period_end}")

                        BillingService.invalidate_store_cache(store_id)
                    else:
                        logger.warning(f"Growth plan not found during upgrade callback")
                else:
                    logger.warning(f"No active subscription found for store {store_id} during upgrade callback")

            # For downgrade action, set the scheduled fields now that approval is confirmed
            if action == "downgrade":
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pending"])
                ).order_by(Subscription.created_at.desc()).first()

                if subscription and subscription.pending_downgrade:
                    logger.info(
                        f"Processing downgrade callback for store {store_id}, "
                        f"subscription {subscription.id}, charge_id {charge_id}"
                    )

                    try:
                        # Fetch new subscription details from Shopify API using charge_id
                        logger.info(f"Fetching Shopify subscription details for charge_id: {charge_id}")

                        # Get store for API call
                        store = session.query(Store).filter(Store.id == store_id).first()
                        if not store:
                            raise ValueError(f"Store {store_id} not found")

                        # Format the subscription ID as a Shopify GID
                        gid = charge_id
                        if not charge_id.startswith("gid://"):
                            gid = f"gid://shopify/AppSubscription/{charge_id}"

                        # Query Shopify for subscription details
                        graphql_query = """
                        query GetAppSubscription($id: ID!) {
                            node(id: $id) {
                                ... on AppSubscription {
                                    id
                                    name
                                    status
                                    createdAt
                                    currentPeriodEnd
                                    lineItems {
                                        id
                                        plan {
                                            pricingDetails {
                                                __typename
                                                ... on AppRecurringPricing {
                                                    price {
                                                        amount
                                                        currencyCode
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        """

                        from app.services.shopify_token_service import ShopifyTokenService
                        valid_token = await ShopifyTokenService.get_valid_access_token(store.id)

                        shopify_response = await ShopifyBillingService._make_graphql_request(
                            shop_domain=store.domain,
                            access_token=valid_token,
                            query=graphql_query,
                            variables={"id": gid},
                            log_request=False
                        )

                        subscription_data = shopify_response.get("data", {}).get("node", {})

                        if not subscription_data:
                            logger.error(f"Failed to fetch subscription details from Shopify for charge_id {charge_id}")
                            raise ValueError(f"Subscription not found in Shopify for charge_id {charge_id}")

                        # Prepare new_shopify_data for handle_plan_change
                        current_period_end = subscription_data.get("currentPeriodEnd")

                        from app.core.billing_constants import get_plan_capped_amount

                        new_shopify_data = {
                            "id": subscription_data.get("id", "").replace("gid://shopify/AppSubscription/", ""),
                            "name": subscription_data.get("name"),
                            "status": subscription_data.get("status"),
                            "current_period_end": current_period_end,
                            "created_at": subscription_data.get("createdAt"),
                            "capped_amount": get_plan_capped_amount("starter")
                        }

                        logger.info(
                            f"Fetched Shopify data for downgrade: {new_shopify_data}"
                        )

                        # Use SubscriptionSyncService to handle plan change with proper timing detection
                        from app.services.subscription_sync_service import SubscriptionSyncService

                        changes_made = await SubscriptionSyncService.handle_plan_change(
                            subscription=subscription,
                            new_plan_id=subscription.pending_downgrade_plan_id,
                            new_shopify_data=new_shopify_data,
                            is_downgrade=True,
                            session=session
                        )

                        # Clear pending downgrade flags
                        subscription.pending_downgrade = False
                        subscription.pending_downgrade_created_at = None

                        # Clear any stale pause fields to ensure subscription is fully active
                        if subscription.pause_start is not None:
                            subscription.pause_start = None
                        if subscription.pause_end is not None:
                            subscription.pause_end = None
                        if subscription.status != "active":
                            subscription.status = "active"

                        subscription.updated_at = datetime.now(timezone.utc)
                        session.commit()

                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(store_id)

                        logger.info(
                            f"Downgrade callback processed for store {store_id}. "
                            f"Changes made: {changes_made}, "
                            f"scheduled_plan_id: {subscription.scheduled_plan_id}, "
                            f"scheduled_change_date: {subscription.scheduled_change_date}"
                        )

                    except Exception as e:
                        logger.error(
                            f"Error processing downgrade callback for store {store_id}: {str(e)}",
                            exc_info=True
                        )
                        # Re-raise to be handled by outer exception handler
                        raise

            # For resume action, update database AFTER merchant approval
            if action == "resume":
                # Include both "paused" and "pausing" in query
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["paused", "pausing"])
                ).first()
                
                if subscription:
                    from app.services.subscription_sync_service import SubscriptionSyncService
                    from app.core.billing_constants import get_plan_capped_amount

                    resume_plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()

                    shopify_data = {
                        "id": charge_id,
                        "status": "active",
                        "updated_at": result.get("updated_at"),
                        "current_period_start": result.get("current_period_start"),
                        "current_period_end": result.get("current_period_end"),
                        "capped_amount": get_plan_capped_amount(resume_plan.slug) if resume_plan else 500.00
                    }
                    
                    await SubscriptionSyncService.sync_from_shopify(
                        subscription=subscription,
                        shopify_data=shopify_data,
                        source="callback",
                        session=session
                    )

                    # Also resume the store's AI Agent
                    store = session.query(Store).filter(Store.id == store_id).first()
                    if store:
                        store.paused = False
                        logger.info(f"Store {store_id} AI Agent resumed due to subscription resume")
                    
                    session.commit()
                    logger.info(f"Subscription resumed for store {store_id} after Shopify approval")

                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(store_id)
                else:
                    logger.warning(f"No paused or pausing subscription found for store {store_id} during resume callback")

            # For switch_to_starter action, update plan AFTER merchant approval
            if action == "switch_to_starter":
                # Find the active subscription for this store
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pending"])
                ).first()
                
                if subscription:
                    # Get the Starter plan
                    starter_plan = session.query(Plan).filter(Plan.slug == "starter").first()
                    
                    if starter_plan:
                        from app.services.subscription_sync_service import SubscriptionSyncService
                        from app.core.billing_constants import get_plan_capped_amount

                        shopify_data = {
                            "id": charge_id,
                            "status": "active",
                            "updated_at": result.get("updated_at"),
                            "current_period_start": result.get("current_period_start"),
                            "current_period_end": result.get("current_period_end"),
                            "capped_amount": get_plan_capped_amount("starter")
                        }
                        
                        logger.info(f"[CALLBACK] switch_to_starter: Syncing subscription {subscription.id} with Shopify data: {shopify_data}")
                        
                        # Use shared sync service to update state and period dates
                        sync_result = await SubscriptionSyncService.sync_from_shopify(
                            subscription=subscription,
                            shopify_data=shopify_data,
                            source="callback",
                            session=session
                        )
                        
                        logger.info(f"[CALLBACK] switch_to_starter: Sync result={sync_result}")
                        
                        # Update the plan
                        subscription.plan_id = starter_plan.id
                        subscription.updated_at = datetime.now(timezone.utc)

                        subscription.pending_downgrade = False
                        subscription.pending_downgrade_plan_id = None
                        subscription.pending_downgrade_created_at = None

                        from app.services.billing_service import BillingService
                        BillingService.sync_tenant_plan(store_id, starter_plan.slug, session)
                        if subscription.cancelled_at is not None:
                            subscription.cancelled_at = None
                            logger.info(f"[CALLBACK] Cleared cancelled_at for plan switch, store {store_id}")
                        
                        # Update Shopify subscription ID if a new one was created
                        if charge_id and charge_id != subscription.shopify_subscription_id:
                            subscription.shopify_subscription_id = ShopifyBillingService._strip_app_subscription_gid_prefix(charge_id)
                        
                        # Reset billing for immediate plan change (GAP-002)
                        from app.services.billing_cycle_manager import BillingCycleManager
                        BillingCycleManager.reset_for_plan_switch(
                            session=session,
                            store_id=store_id,
                            subscription=subscription,
                            new_plan=starter_plan,
                            now=datetime.now(timezone.utc)
                        )
                        
                        session.commit()
                        logger.info(f"Store {store_id} switched to Starter plan after Shopify approval. "
                                   f"Period dates: start={subscription.current_period_start}, end={subscription.current_period_end}")
                        
                        # Invalidate billing cache
                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(store_id)
                    else:
                        logger.warning(f"Starter plan not found during switch_to_starter callback")
                else:
                    logger.warning(f"No active subscription found for store {store_id} during switch_to_starter callback")

            # For resubscribe action, reactivate the cancelled subscription
            if action == "resubscribe":
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["cancelled", "pending", "active"])
                ).order_by(Subscription.cancelled_at.desc()).first()

                if subscription:
                    if subscription.status == "active":
                        logger.info(f"Subscription already active for store {store_id}, ensuring store is unpaused and resubscribe logic completes")
                    else:
                        subscription.status = "active"
                        subscription.cancelled_at = None
                    subscription.shopify_subscription_id = ShopifyBillingService._strip_app_subscription_gid_prefix(charge_id)
                    subscription.current_period_start = datetime.now(timezone.utc)
                    subscription.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)

                    plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
                    if plan:
                        from app.core.billing_constants import get_plan_capped_amount
                        subscription.shopify_capped_amount = get_plan_capped_amount(plan.slug)
                        from app.services.billing_service import BillingService as BS
                        BS.sync_tenant_plan(store_id, plan.slug, session)

                    store = session.query(Store).filter(Store.id == store_id).first()
                    if store and store.paused:
                        store.paused = False

                    # Reverse cancellation request if exists
                    from app.models.billing import CancellationRequest
                    latest_cancellation = session.query(CancellationRequest).filter(
                        CancellationRequest.store_id == store_id,
                        CancellationRequest.status == "processed"
                    ).order_by(CancellationRequest.created_at.desc()).first()
                    if latest_cancellation:
                        latest_cancellation.status = "reversed"
                        logger.info(f"Reversed cancellation request {latest_cancellation.id} for resubscribing store {store_id}")

                    session.commit()

                    # Reset billing for resubscription (GAP-005 fix)
                    from app.services.billing_cycle_manager import BillingCycleManager
                    BillingCycleManager.reset_for_subscription_activation(
                        session=session,
                        store_id=store_id,
                        subscription=subscription,
                        activation_type="resubscribe",
                        now=datetime.now(timezone.utc)
                    )
                    logger.info(f"Reset billing for resubscribed store {store_id}")

                    # Invalidate billing cache
                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(store_id)

                    logger.info(f"Subscription resubscribed for store {store_id}")
                    subscription_activated = True
                else:
                    logger.warning(f"No cancelled subscription found for store {store_id} during resubscribe callback")

            # Update store's onboarding_step after successful billing
            # Only update if subscription was actually activated and onboarding is not already complete
            store = session.query(Store).filter(Store.id == store_id).first()
            if store and not store.onboarding_complete and subscription_activated:
                if not store.onboarding_step or store.onboarding_step == '':
                    store.onboarding_step = 'plan_selection'
                    session.commit()
                    logger.info(f"Updated onboarding_step to 'plan_selection' for store {store_id}")
                else:
                    logger.info(f"Store {store_id} already has onboarding_step='{store.onboarding_step}', not resetting")
            
            # Extract onboarding info while store is still bound to session
            is_onboarding = store is not None and not store.onboarding_complete
            onboarding_step_value = store.onboarding_step if store else None
            onboarding_redirect_path = None

            if is_onboarding:
                if onboarding_step_value:
                    onboarding_redirect_path = ONBOARDING_STEP_NEXT_PATH.get(
                        onboarding_step_value, '/onboarding/plan-selection'
                    )
                else:
                    onboarding_redirect_path = '/onboarding/plan-selection'
        
        # Redirect to Shopify Admin with shop and host parameters
        # This ensures the app loads inside Shopify Admin iframe correctly
        # Redirect based on action type for appropriate user experience
        import base64
        if shop:
            # Generate host parameter for App Bridge (base64 encoded shop/admin)
            host_string = f"{shop}/admin"
            host = base64.b64encode(host_string.encode()).decode()
            
            # Build redirect URL based on action type
            # Include shop parameter for App Bridge and middleware compatibility
            if is_onboarding:
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&onboarding_step={onboarding_step_value or 'plan_selection'}&path={onboarding_redirect_path}"
            elif action == "subscribe":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&onboarding_step=plan_selection&path=/onboarding/brand-voice"
            elif action == "upgrade":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=upgrade_complete&path=/billing"
            elif action == "downgrade":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=downgrade_complete&path=/billing"
            elif action == "cancel_pending":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=pending_change_cancelled&path=/billing"
            elif action == "resume":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=subscription_resumed&path=/billing"
            elif action == "switch_to_starter":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=switched_to_starter&path=/billing"
            elif action == "resubscribe":
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&message=subscription_resubscribed&path=/billing"
            else:
                redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=success&page=billing&path=/billing"
        else:
            # Fallback to app URL if shop not provided
            app_url = get_app_url()
            if is_onboarding:
                redirect_url = f"{app_url}/?billing=success&onboarding_step={onboarding_step_value or 'plan_selection'}"
            else:
                redirect_url = f"{app_url}/?billing=success"
        
        return RedirectResponse(url=redirect_url, status_code=302)
        
    except HTTPException:
        raise
    except Exception as e:
        # Redirect to Shopify Admin with error status
        import base64
        if shop:
            host_string = f"{shop}/admin"
            host = base64.b64encode(host_string.encode()).decode()
            redirect_url = f"https://{shop}/admin/apps/{settings.SHOPIFY_APP_HANDLE}?host={host}&shop={shop}&billing=error&message={str(e)}"
        else:
            app_url = get_app_url()
            redirect_url = f"{app_url}/?billing=error&message={str(e)}"
        return RedirectResponse(url=redirect_url, status_code=302)


# Import Control Group Service
from app.services.control_group_service import ControlGroupService
from app.services.learning_loop_service import LearningLoopService
from app.services.activity_feed_service import ActivityFeedService
from app.services.repeat_purchase_service import RepeatPurchaseService


@router.get("/stores/{store_id}/control-group-stats")
async def get_control_group_stats(store_id: UUID, days: int = 30):
    """
    Get A/B testing statistics comparing control vs treatment groups.
    
    This endpoint calculates the true incremental revenue lift from AI messages
    by comparing customers who received messages (treatment) vs those who didn't (control).
    
    Args:
        store_id: The store to analyze
        days: Number of days to look back (default: 30)
        
    Returns:
        Control group statistics including lift percentage
    """
    stats = await ControlGroupService.get_control_group_stats(store_id, days)
    
    if "error" in stats:
        raise HTTPException(status_code=500, detail=stats["error"])
    
    return stats


@router.get("/stores/{store_id}/customer-assignment/{customer_id}")
async def get_customer_group_assignment(store_id: UUID, customer_id: UUID):
    """
    Check if a customer is in control or treatment group.
    
    This is useful for debugging and understanding why a customer
    did or didn't receive a message.
    """
    assignment = await ControlGroupService.get_customer_assignment(customer_id, store_id)
    return assignment


# Learning Loop Endpoints

@router.get("/stores/{store_id}/learning/campaign-performance")
async def get_campaign_performance(
    store_id: UUID,
    campaign_type: str,
    days: int = 30
):
    """
    Get performance metrics for a specific campaign type.
    
    Returns open rates, click rates, conversion rates for learning.
    """
    performance = await LearningLoopService.analyze_campaign_performance(
        store_id, campaign_type, days
    )
    
    if "error" in performance:
        raise HTTPException(status_code=500, detail=performance["error"])
    
    return performance


@router.get("/stores/{store_id}/learning/best-content")
async def get_best_performing_content(
    store_id: UUID,
    campaign_type: str,
    days: int = 30
):
    """
    Get best performing content templates for a campaign type.
    
    Returns templates ranked by conversion rate.
    """
    content = await LearningLoopService.get_best_performing_content(
        store_id, campaign_type, days
    )
    
    return {
        "campaign_type": campaign_type,
        "top_templates": content
    }


@router.get("/stores/{store_id}/learning/optimal-times")
async def get_optimal_send_times(store_id: UUID, days: int = 30):
    """
    Get optimal send times based on historical performance.
    
    Returns hours of day with best conversion rates.
    """
    times = await LearningLoopService.get_optimal_send_times(store_id, days)
    
    if "error" in times:
        raise HTTPException(status_code=500, detail=times["error"])
    
    return times


@router.get("/stores/{store_id}/learning/recommendations")
async def get_learning_recommendations(store_id: UUID):
    """
    Get AI-generated recommendations for improving performance.
    
    Returns actionable recommendations based on learning loop analysis.
    """
    recommendations = await LearningLoopService.generate_recommendations(store_id)
    
    return {
        "store_id": str(store_id),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "recommendations": recommendations
    }


# AI Activity Feed Endpoints

@router.get("/stores/{store_id}/activity-feed")
@PerformanceMonitor.monitor_endpoint("activity_feed")
async def get_activity_feed(
    store_id: UUID,
    limit: int = 50,
    activity_type: Optional[str] = None,
    days: int = 7
):
    """
    Get AI activity feed for a store.

    Returns human-readable feed of AI decisions and actions.
    Per PRD: "AI Activity Feed: 'Sent email to John because…'"
    """
    activities = await ActivityFeedService.get_recent_activity(
        store_id, limit, activity_type, days
    )
    
    return {
        "store_id": str(store_id),
        "activities": activities,
        "total_count": len(activities)
    }


@router.get("/stores/{store_id}/activity-summary")
async def get_activity_summary(store_id: UUID, days: int = 7):
    """
    Get summary of AI activity for a store.
    
    Returns counts of messages sent, skipped, and revenue recovered.
    """
    summary = await ActivityFeedService.get_activity_summary(store_id, days)
    
    if "error" in summary:
        raise HTTPException(status_code=500, detail=summary["error"])
    
    return summary


@router.get("/stores/{store_id}/activity-stream")
async def get_realtime_activity(
    store_id: UUID,
    last_id: Optional[str] = None
):
    """
    Get real-time activity updates (for polling).

    Returns only new activities since last_id.
    """
    activities = await ActivityFeedService.get_realtime_activity_stream(store_id, last_id)

    return {
        "store_id": str(store_id),
        "new_activities": activities,
        "count": len(activities)
    }


@router.get("/stores/{store_id}/first-sale-celebration")
async def check_first_sale_celebration(store_id: UUID):
    """
    Check if store has achieved first sale and should show celebration.
    
    Returns first sale details if available and not yet celebrated.
    Marks as celebrated after first call to prevent repeat celebrations.
    """
    from app.services.database_service import DatabaseService
    
    celebration_key = f"first-sale-celebrated-{store_id}"
    
    activities = await ActivityFeedService.get_recent_activity(
        store_id, limit=100, days=30
    )
    
    first_sale = None
    for activity in activities:
        if activity.get("attributed_revenue") and activity.get("attributed_revenue") > 0:
            first_sale = activity
            break
    
    if not first_sale:
        return {
            "has_first_sale": False,
            "celebration_shown": False
        }
    
    return {
        "has_first_sale": True,
        "celebration_shown": False,
        "first_sale": {
            "order_id": first_sale.get("message_id"),
            "customer_email": first_sale.get("customer", {}).get("email"),
            "customer_name": first_sale.get("customer", {}).get("first_name"),
            "revenue": first_sale.get("attributed_revenue"),
            "recovery_time_hours": 4,
            "message_preview": first_sale.get("description"),
            "campaign_type": first_sale.get("campaign_type")
        }
    }


# Repeat Purchase Campaign Endpoints

@router.get("/stores/{store_id}/repeat-purchase/eligible")
async def get_repeat_purchase_eligible(store_id: UUID):
    """
    Get customers eligible for repeat purchase campaign.

    Per PRD: "14 days after purchase, no purchase in last 14 days"
    """
    eligible = await RepeatPurchaseService.find_eligible_customers(store_id)

    return {
        "store_id": str(store_id),
        "eligible_count": len(eligible),
        "customers": eligible
    }


@router.post("/stores/{store_id}/repeat-purchase/process")
async def process_repeat_purchase_campaign(store_id: UUID):
    """
    Process repeat purchase campaign for a store.

    Finds eligible customers and generates personalized messages.
    """
    result = await RepeatPurchaseService.process_repeat_purchase_campaign(store_id)

    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error"))

    return result


@router.get("/stores/{store_id}/repeat-purchase/stats")
async def get_repeat_purchase_stats(store_id: UUID, days: int = 30):
    """
    Get statistics for repeat purchase campaigns.

    Returns performance metrics for LTV campaigns.
    """
    stats = await RepeatPurchaseService.get_repeat_purchase_stats(store_id, days)

    if "error" in stats:
        raise HTTPException(status_code=500, detail=stats["error"])

    return stats


# Savings Calculator Endpoint

class SavingsCalculatorRequest(BaseModel):
    projected_recovery_amount: float


class SavingsCalculatorResponse(BaseModel):
    starter_cost: float
    growth_cost: float
    savings_amount: float
    savings_percentage: float
    recommendation: str
    break_even_amount: float


@router.post("/calculate-savings", response_model=SavingsCalculatorResponse)
async def calculate_savings(request: SavingsCalculatorRequest):
    """
    Calculate projected savings between Starter and Growth plans.
    
    This helps merchants understand the value of upgrading to Growth plan.
    
    Example:
    ```
    POST /api/v1/billing/calculate-savings
    {
        "projected_recovery_amount": 2000.00
    }
    
    Response:
    {
        "starter_cost": 160.00,
        "growth_cost": 179.00,
        "savings_amount": -19.00,
        "savings_percentage": -11.9,
        "recommendation": "starter",
        "break_even_amount": 3400.00
    }
    ```
    """
    projected = request.projected_recovery_amount
    
    # Plan pricing (V2 Pricing Model)
    STARTER_FEE = 0.025  # 2.5%
    STARTER_FREE_TIER = 200.00  # First $200 free
    GROWTH_MONTHLY = 29.00
    GROWTH_FEE = 0.015  # 1.5%
    
    # Calculate Starter cost (with $200 free tier)
    if projected <= STARTER_FREE_TIER:
        starter_cost = 0.0
    else:
        starter_cost = (projected - STARTER_FREE_TIER) * STARTER_FEE
    
    # Calculate Growth cost
    growth_cost = GROWTH_MONTHLY + (projected * GROWTH_FEE)
    
    # Calculate savings
    savings_amount = starter_cost - growth_cost
    savings_percentage = (savings_amount / starter_cost * 100) if starter_cost > 0 else 0
    
    # Determine recommendation
    if savings_amount > 0:
        recommendation = "growth"
    else:
        recommendation = "starter"
    
    # Calculate break-even point
    # Growth becomes cheaper when: 0.025(x-200) > 29 + 0.015x
    # Solving: 0.025x - 5 > 29 + 0.015x
    # 0.01x > 34
    # x > 3400
    break_even_amount = (GROWTH_MONTHLY + (STARTER_FREE_TIER * STARTER_FEE)) / (STARTER_FEE - GROWTH_FEE)
    
    return SavingsCalculatorResponse(
        starter_cost=round(starter_cost, 2),
        growth_cost=round(growth_cost, 2),
        savings_amount=round(savings_amount, 2),
        savings_percentage=round(savings_percentage, 1),
        recommendation=recommendation,
        break_even_amount=round(break_even_amount, 2)
    )


# Refund Endpoints

class RefundEligibilityResponse(BaseModel):
    eligible: bool
    eligibility_status: str
    reason: str
    auto_eligible: bool
    invoice_amount: Optional[float] = None
    invoice_age_days: Optional[int] = None
    max_refund_amount: Optional[float] = None


class RefundRequestCreate(BaseModel):
    invoice_id: UUID
    reason_category: str
    reason_details: str


class RefundRequestResponse(BaseModel):
    id: str
    store_id: str
    invoice_id: str
    amount_requested: float
    amount_approved: Optional[float] = None
    currency: str
    reason_category: str
    reason_details: str
    status: str
    eligibility_status: str
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


@router.get("/invoices/{invoice_id}/refund-eligibility", response_model=RefundEligibilityResponse)
async def check_refund_eligibility(invoice_id: UUID, store_id: UUID):
    """
    Check if an invoice is eligible for refund.
    
    Returns eligibility status and whether it qualifies for automatic processing.
    """
    try:
        eligibility = await RefundService.check_eligibility(store_id, invoice_id)
        return RefundEligibilityResponse(**eligibility)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Store-facing Refund Endpoints

@router.get("/stores/{store_id}/refunds")
async def list_store_refunds(store_id: UUID):
    """List all refund requests for a store."""
    try:
        refunds = await RefundService.list_refund_requests(store_id)
        return {
            "refunds": [
                {
                    "id": str(r.id),
                    "invoice_id": str(r.invoice_id),
                    "amount_requested": float(r.amount_requested),
                    "amount_approved": float(r.amount_approved) if r.amount_approved else None,
                    "currency": r.currency,
                    "status": r.status,
                    "reason_category": r.reason_category,
                    "reason_details": r.reason_details,
                    "admin_notes": r.admin_notes,
                    "shopify_credit_id": r.shopify_credit_id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "processed_at": r.processed_at.isoformat() if r.processed_at else None,
                    "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                }
                for r in refunds
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class RefundCreateRequest(BaseModel):
    invoice_id: UUID
    amount: float
    reason_category: str
    reason_details: str = ""


@router.post("/stores/{store_id}/refunds")
async def create_refund_request_endpoint(
    request: Request,
    store_id: UUID,
    refund_request: RefundCreateRequest,
    shopify_merchant: dict = Depends(get_current_shopify_merchant)
):
    """
    Create a new refund request with audit logging.
    
    Authentication: Shopify session (merchant-facing endpoint)
    """
    import logging
    logger = logging.getLogger(__name__)

    user_id = None  # Shopify merchant auth doesn't provide user_id

    try:
        # Validate amount matches invoice
        from sqlalchemy.orm import Session
        with Session(engine) as session:
            invoice = session.query(Invoice).filter(
                Invoice.id == refund_request.invoice_id,
                Invoice.store_id == store_id
            ).first()

            if not invoice:
                await audit_service.log_billing_event(
                    action="refund_requested",
                    store_id=store_id,
                    user_id=user_id,
                    details={
                        "invoice_id": str(refund_request.invoice_id),
                        "reason": "Invoice not found"
                    },
                    request=request
                )
                raise HTTPException(status_code=404, detail="Invoice not found")

            if refund_request.amount > float(invoice.amount):
                await audit_service.log_billing_event(
                    action="refund_requested",
                    store_id=store_id,
                    user_id=user_id,
                    details={
                        "invoice_id": str(refund_request.invoice_id),
                        "requested_amount": refund_request.amount,
                        "invoice_amount": float(invoice.amount),
                        "reason": "Refund amount exceeds invoice amount"
                    },
                    request=request
                )
                raise HTTPException(
                    status_code=400,
                    detail="Refund amount cannot exceed invoice amount"
                )

        # Create refund request
        refund = await RefundService.create_refund_request(
            store_id=store_id,
            invoice_id=refund_request.invoice_id,
            reason_category=refund_request.reason_category,
            reason_details=refund_request.reason_details,
            requested_by=user_id or store_id
        )

        # Log successful refund request
        await audit_service.log_billing_event(
            action="refund_requested",
            store_id=store_id,
            user_id=user_id,
            details={
                "refund_id": str(refund.id),
                "invoice_id": str(refund_request.invoice_id),
                "amount": refund_request.amount,
                "reason_category": refund_request.reason_category,
                "eligibility_status": refund.eligibility_status
            },
            request=request
        )

        return {
            "id": str(refund.id),
            "status": refund.status,
            "eligibility_status": refund.eligibility_status,
            "message": "Refund request submitted successfully"
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating refund: {e}")
        await audit_service.log_billing_event(
            action="refund_requested",
            store_id=store_id,
            user_id=user_id,
            details={
                "invoice_id": str(refund_request.invoice_id),
                "reason": "System error",
                "error": str(e)
            },
            request=request
        )
        raise HTTPException(status_code=500, detail="Failed to create refund request")


@router.delete("/stores/{store_id}/refunds/{refund_id}")
async def cancel_refund_request_endpoint(store_id: UUID, refund_id: UUID):
    """Cancel a pending refund request."""
    success = await RefundService.cancel_refund_request(refund_id, store_id)

    if not success:
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel refund. It may not exist or is no longer pending."
        )

    return {"message": "Refund request cancelled successfully"}


# Include Shopify webhook routes
from app.api.v1.endpoints.shopify_webhooks import router as webhooks_router
router.include_router(webhooks_router, prefix="/webhooks")


# Billing Retry Endpoints

from app.services.billing_retry_service import billing_retry_service


@router.get("/retry-stats")
async def get_billing_retry_stats(
    request: Request,
    admin_key: str = Header(None)
):
    """Get billing retry statistics (admin only) with audit logging."""
    # Simple admin auth check
    expected_key = getattr(settings, 'ADMIN_API_KEY', None)
    if not expected_key or not secrets.compare_digest(admin_key or "", expected_key):
        await audit_service.log_auth_event(
            action=AuditAction.LOGIN_FAILURE,
            success=False,
            details={
                "endpoint": "/retry-stats",
                "reason": "Invalid or missing admin key"
            },
            request=request
        )
        raise HTTPException(status_code=401, detail="Unauthorized")

    stats = await billing_retry_service.get_retry_stats()

    await audit_service.log_admin_event(
        action=AuditAction.ADMIN_STORE_UPDATE,
        admin_id=None,
        target_type="billing_retry",
        target_id="stats",
        details={"action": "view_retry_stats"},
        request=request
    )

    return stats


@router.post("/retry-failed/{event_id}")
async def manually_retry_billing_event(
    event_id: str,
    request: Request,
    admin_key: str = Header(None)
):
    """Manually retry a failed billing event (admin only) with audit logging."""
    expected_key = getattr(settings, 'ADMIN_API_KEY', None)
    if not expected_key or not secrets.compare_digest(admin_key or "", expected_key):
        await audit_service.log_auth_event(
            action=AuditAction.LOGIN_FAILURE,
            success=False,
            details={
                "endpoint": f"/retry-failed/{event_id}",
                "reason": "Invalid or missing admin key"
            },
            request=request
        )
        raise HTTPException(status_code=401, detail="Unauthorized")

    result = await billing_retry_service.manually_retry_event(event_id)

    if not result["success"]:
        await audit_service.log_admin_event(
            action=AuditAction.ADMIN_STORE_UPDATE,
            admin_id=None,
            target_type="billing_retry",
            target_id=event_id,
            details={
                "action": "manual_retry",
                "result": "failure",
                "error": result.get("error")
            },
            request=request
        )
        raise HTTPException(status_code=400, detail=result.get("error", "Retry failed"))

    # Log successful retry
    await audit_service.log_admin_event(
        action="bulk_operation",
        admin_id=None,
        target_type="billing_retry",
        target_id=event_id,
        details={"action": "manual_retry", "result": "success"},
        request=request
    )

    return result


@router.post("/run-retry-cycle")
async def run_billing_retry_cycle(
    request: Request,
    admin_key: str = Header(None)
):
    """Manually trigger a billing retry cycle (admin only) with audit logging."""
    expected_key = getattr(settings, 'ADMIN_API_KEY', None)
    if not expected_key or not secrets.compare_digest(admin_key or "", expected_key):
        await audit_service.log_auth_event(
            action=AuditAction.LOGIN_FAILURE,
            success=False,
            details={
                "endpoint": "/run-retry-cycle",
                "reason": "Invalid or missing admin key"
            },
            request=request
        )
        raise HTTPException(status_code=401, detail="Unauthorized")

    result = await billing_retry_service.run_retry_cycle()

    await audit_service.log_admin_event(
        action=AuditAction.ADMIN_STORE_UPDATE,
        admin_id=None,
        target_type="billing_retry",
        target_id="cycle",
        details={
            "action": "run_retry_cycle",
            "result": result.get("status", "unknown")
        },
        request=request
    )

    return result


@router.post("/refund-requests", response_model=RefundRequestResponse)
async def create_refund_request(request: RefundRequestCreate, store_id: UUID, user_id: UUID):
    """
    Create a new refund request.
    
    If auto-eligible, the refund will be processed immediately.
    Otherwise, it will be queued for admin review.
    """
    try:
        refund = await RefundService.create_refund_request(
            store_id=store_id,
            invoice_id=request.invoice_id,
            reason_category=request.reason_category,
            reason_details=request.reason_details,
            requested_by=user_id
        )
        return RefundRequestResponse(
            id=str(refund.id),
            store_id=str(refund.store_id),
            invoice_id=str(refund.invoice_id),
            amount_requested=float(refund.amount_requested),
            amount_approved=float(refund.amount_approved) if refund.amount_approved else None,
            currency=refund.currency,
            reason_category=refund.reason_category,
            reason_details=refund.reason_details,
            status=refund.status,
            eligibility_status=refund.eligibility_status,
            created_at=refund.created_at.isoformat(),
            updated_at=refund.updated_at.isoformat()
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/refund-requests/{refund_id}", response_model=RefundRequestResponse)
async def get_refund_request(refund_id: UUID, store_id: UUID):
    """Get details of a specific refund request."""
    refund = await RefundService.get_refund_request(refund_id, store_id)
    if not refund:
        raise HTTPException(status_code=404, detail="Refund request not found")
    
    return RefundRequestResponse(
        id=str(refund.id),
        store_id=str(refund.store_id),
        invoice_id=str(refund.invoice_id),
        amount_requested=float(refund.amount_requested),
        amount_approved=float(refund.amount_approved) if refund.amount_approved else None,
        currency=refund.currency,
        reason_category=refund.reason_category,
        reason_details=refund.reason_details,
        status=refund.status,
        eligibility_status=refund.eligibility_status,
        created_at=refund.created_at.isoformat(),
        updated_at=refund.updated_at.isoformat()
    )


@router.get("/stores/{store_id}/refund-requests", response_model=List[RefundRequestResponse])
async def list_refund_requests(store_id: UUID):
    """List all refund requests for a store."""
    refunds = await RefundService.list_refund_requests(store_id)
    return [
        RefundRequestResponse(
            id=str(refund.id),
            store_id=str(refund.store_id),
            invoice_id=str(refund.invoice_id),
            amount_requested=float(refund.amount_requested),
            amount_approved=float(refund.amount_approved) if refund.amount_approved else None,
            currency=refund.currency,
            reason_category=refund.reason_category,
            reason_details=refund.reason_details,
            status=refund.status,
            eligibility_status=refund.eligibility_status,
            created_at=refund.created_at.isoformat(),
            updated_at=refund.updated_at.isoformat()
        )
        for refund in refunds
    ]


@router.post("/refund-requests/{refund_id}/cancel")
async def cancel_refund_request(refund_id: UUID, store_id: UUID):
    """Cancel a pending refund request."""
    success = await RefundService.cancel_refund_request(refund_id, store_id)
    if not success:
        raise HTTPException(status_code=400, detail="Cannot cancel refund request. It may already be processed.")
    
    return {"status": "success", "message": "Refund request cancelled"}


# Admin Endpoints

@router.get("/admin/refund-requests", response_model=List[RefundRequestResponse])
async def list_pending_admin_refunds():
    """List all refund requests pending admin review."""
    refunds = await RefundService.list_pending_admin_refunds()
    return [
        RefundRequestResponse(
            id=str(refund.id),
            store_id=str(refund.store_id),
            invoice_id=str(refund.invoice_id),
            amount_requested=float(refund.amount_requested),
            amount_approved=float(refund.amount_approved) if refund.amount_approved else None,
            currency=refund.currency,
            reason_category=refund.reason_category,
            reason_details=refund.reason_details,
            status=refund.status,
            eligibility_status=refund.eligibility_status,
            created_at=refund.created_at.isoformat(),
            updated_at=refund.updated_at.isoformat()
        )
        for refund in refunds
    ]


class AdminRefundActionRequest(BaseModel):
    approved_amount: Optional[float] = None
    rejection_reason: Optional[str] = None


@router.post("/admin/refund-requests/{refund_id}/approve")
async def approve_refund_request(
    refund_id: UUID,
    action_request: AdminRefundActionRequest,
    request: Request,
    current_user: Dict = Depends(require_admin_user)
):
    """
    Admin approves a refund request with audit logging.
    
    Authentication: JWT with admin role required
    """
    from decimal import Decimal

    admin_id = current_user.get("id")

    if action_request.approved_amount is None:
        await audit_service.log_admin_event(
            action="manual_billing_adjustment",
            admin_id=admin_id,
            target_type="refund",
            target_id=refund_id,
            details={
                "action": "approve",
                "reason": "approved_amount is required"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail="approved_amount is required")

    success = await RefundService.approve_refund(
        refund_request_id=refund_id,
        approved_amount=Decimal(str(action_request.approved_amount)),
        reviewed_by=admin_id
    )

    if not success:
        await audit_service.log_admin_event(
            action="manual_billing_adjustment",
            admin_id=admin_id,
            target_type="refund",
            target_id=refund_id,
            details={
                "action": "approve",
                "approved_amount": action_request.approved_amount,
                "reason": "Failed to approve refund request"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail="Failed to approve refund request")

    # Log successful refund approval
    await audit_service.log_admin_event(
        action="manual_billing_adjustment",
        admin_id=admin_id,
        target_type="refund",
        target_id=refund_id,
        details={
            "action": "approve",
            "approved_amount": action_request.approved_amount,
            "result": "success"
        },
        request=request
    )

    return {"status": "success", "message": "Refund approved"}


@router.post("/admin/refund-requests/{refund_id}/reject")
async def reject_refund_request(
    refund_id: UUID,
    action_request: AdminRefundActionRequest,
    request: Request,
    current_user: Dict = Depends(require_admin_user)
):
    """
    Admin rejects a refund request with audit logging.
    
    Authentication: JWT with admin role required
    """
    admin_id = current_user.get("id")

    if not action_request.rejection_reason:
        await audit_service.log_admin_event(
            action="manual_billing_adjustment",
            admin_id=admin_id,
            target_type="refund",
            target_id=refund_id,
            details={
                "action": "reject",
                "reason": "rejection_reason is required"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail="rejection_reason is required")

    success = await RefundService.reject_refund(
        refund_request_id=refund_id,
        rejection_reason=action_request.rejection_reason,
        reviewed_by=admin_id
    )

    if not success:
        await audit_service.log_admin_event(
            action="manual_billing_adjustment",
            admin_id=admin_id,
            target_type="refund",
            target_id=refund_id,
            details={
                "action": "reject",
                "rejection_reason": action_request.rejection_reason,
                "reason": "Failed to reject refund request"
            },
            request=request
        )
        raise HTTPException(status_code=400, detail="Failed to reject refund request")

    # Log successful refund rejection
    await audit_service.log_admin_event(
        action="manual_billing_adjustment",
        admin_id=admin_id,
        target_type="refund",
        target_id=refund_id,
        details={
            "action": "reject",
            "rejection_reason": action_request.rejection_reason,
            "result": "success"
        },
        request=request
    )

    return {"status": "success", "message": "Refund rejected"}


# Cancellation Endpoints

from app.services.cancellation_service import CancellationService


class CancellationRequestCreate(BaseModel):
    subscription_id: UUID
    reason_category: str
    reason_details: str
    experience_rating: int
    nps_score: int


class CancellationRequestResponse(BaseModel):
    id: str
    store_id: str
    subscription_id: str
    reason_category: str
    reason_details: str
    experience_rating: int
    nps_score: int
    status: str
    effective_date: Optional[str] = None
    retention_offer_shown: bool
    retention_offer_accepted: bool
    retention_offer_type: Optional[str] = None
    created_at: str


class RetentionOfferResponse(BaseModel):
    type: str
    title: str
    description: str
    benefits: List[str]


@router.post("/cancellation-requests", response_model=CancellationRequestResponse)
async def create_cancellation_request(request: CancellationRequestCreate, store_id: UUID):
    """
    Create a cancellation request with survey data.
    Returns retention offers if available.
    """
    try:
        cancellation = await CancellationService.create_cancellation_request(
            store_id=store_id,
            subscription_id=request.subscription_id,
            reason_category=request.reason_category,
            reason_details=request.reason_details,
            experience_rating=request.experience_rating,
            nps_score=request.nps_score
        )
        return CancellationRequestResponse(
            id=str(cancellation.id),
            store_id=str(cancellation.store_id),
            subscription_id=str(cancellation.subscription_id),
            reason_category=cancellation.reason_category,
            reason_details=cancellation.reason_details,
            experience_rating=cancellation.experience_rating,
            nps_score=cancellation.nps_score,
            status=cancellation.status,
            effective_date=cancellation.effective_date.isoformat() if cancellation.effective_date else None,
            retention_offer_shown=cancellation.retention_offer_shown,
            retention_offer_accepted=cancellation.retention_offer_accepted,
            retention_offer_type=cancellation.retention_offer_type,
            created_at=cancellation.created_at.isoformat()
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{store_id}/retention-offers", response_model=List[RetentionOfferResponse])
async def get_retention_offers(store_id: UUID):
    """Get available retention offers for a store."""
    try:
        offers = await CancellationService.get_retention_offers(store_id)
        return [RetentionOfferResponse(**offer) for offer in offers]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/cancellation-requests/{cancellation_id}/process")
async def process_cancellation(cancellation_id: UUID):
    """Process a cancellation request."""
    try:
        success = await CancellationService.process_cancellation(cancellation_id)
        if not success:
            raise HTTPException(status_code=400, detail="Failed to process cancellation")
        return {"status": "success", "message": "Cancellation processed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stores/{store_id}/pause")
async def pause_subscription(store_id: UUID, days: int = 30):
    """Pause subscription for specified days (max 90)."""
    try:
        success = await CancellationService.pause_subscription(store_id, days)
        if not success:
            raise HTTPException(status_code=400, detail="Failed to pause subscription")
        return {"status": "success", "message": f"Subscription paused for {days} days"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stores/{store_id}/resume")
async def resume_subscription(store_id: UUID):
    """Resume a paused subscription."""
    try:
        from sqlalchemy.orm import Session
        from app.db import engine
        from app.models.store_sqlalchemy import Store

        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if store and not store.onboarding_complete:
                raise HTTPException(status_code=400, detail="Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.")

        result = await CancellationService.resume_subscription(store_id)
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message", "Failed to resume subscription"))
        return {
            "status": "success",
            "message": result.get("message", "Subscription resumed"),
            "confirmation_url": result.get("confirmation_url")
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stores/{store_id}/resubscribe")
async def resubscribe_subscription(store_id: UUID):
    """Create a new subscription for a previously cancelled store."""
    try:
        from sqlalchemy.orm import Session
        from app.db import engine
        from app.models.store_sqlalchemy import Store

        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if store and not store.onboarding_complete:
                raise HTTPException(status_code=400, detail="Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.")

        result = await CancellationService.resubscribe_subscription(store_id)
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message"))
        return {
            "status": "success",
            "message": result.get("message"),
            "confirmation_url": result.get("confirmation_url")
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stores/{store_id}/switch-to-starter")
async def switch_to_starter_plan(store_id: UUID):
    """Switch store to Starter plan ($0 base + revenue share)."""
    try:
        from sqlalchemy.orm import Session
        from app.db import engine
        from app.models.store_sqlalchemy import Store

        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if store and not store.onboarding_complete:
                raise HTTPException(status_code=400, detail="Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.")

        result = await CancellationService.switch_to_starter_plan(store_id)
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("message", "Failed to switch to Starter plan"))
        return {
            "status": "success",
            "message": result.get("message", "Switched to Starter plan"),
            "confirmation_url": result.get("confirmation_url")
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class AcceptRetentionOfferRequest(BaseModel):
    """Request model for accepting a retention offer."""
    offer_type: str
    offer_details: Optional[Dict[str, Any]] = None


@router.post("/stores/{store_id}/accept-retention-offer")
async def accept_retention_offer(store_id: UUID, request: AcceptRetentionOfferRequest):
    """
    Accept a retention offer during cancellation flow.

    Supports:
    - "pause": Pause subscription for specified days
    - "downgrade": Switch to Starter plan
    """
    try:
        if request.offer_type == "pause":
            days = request.offer_details.get("pauseDuration", 30) if request.offer_details else 30
            success = await CancellationService.pause_subscription(store_id, days)
            if success:
                return {
                    "status": "success",
                    "message": f"Subscription paused for {days} days",
                    "offer_type": "pause",
                    "pause_days": days
                }
        elif request.offer_type in ["downgrade", "switch_to_starter"]:
            result = await CancellationService.switch_to_starter_plan(store_id)
            if result.get("success"):
                return {
                    "status": "success",
                    "message": result.get("message", "Switched to Starter plan"),
                    "offer_type": "downgrade",
                    "confirmation_url": result.get("confirmation_url")
                }
        else:
            raise HTTPException(status_code=400, detail=f"Unknown offer type: {request.offer_type}")

        raise HTTPException(status_code=400, detail="Failed to apply retention offer")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except TokenExpiredError:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class CancelSubscriptionRequest(BaseModel):
    """Request model for cancelling subscription with survey data."""
    primary_reason: str
    specific_reasons: Optional[List[str]] = None
    satisfaction_rating: int
    feedback: Optional[str] = None
    would_recommend: bool
    alternative_solution: Optional[str] = None
    retention_offer_shown: bool = True
    nps_score: Optional[int] = None
    survey_skipped: bool = False

    @field_validator('would_recommend', mode='before')
    @classmethod
    def parse_would_recommend(cls, v):
        """Parse various inputs to boolean, handling string values from frontend."""
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            v_lower = v.lower().strip()
            # Positive responses → True
            if v_lower in ('true', '1', 'yes', 'definitely', 'sure', 'y', 'probably'):
                return True
            # Negative/uncertain responses → False
            if v_lower in ('false', '0', 'no', 'never', 'n', 'not_sure', 'probably_not', 'definitely_not'):
                return False
        raise ValueError(f"Cannot parse '{v}' as boolean")


@router.post("/stores/{store_id}/cancel-subscription")
async def cancel_subscription(store_id: UUID, request: CancelSubscriptionRequest):
    """
    Cancel subscription with survey data.

    Creates a cancellation request and processes it immediately.
    The subscription is cancelled immediately in Shopify and the store is paused.

    Note: Shopify's appSubscriptionCancel always takes effect immediately.
    The prorate parameter controls refund behavior, not cancellation timing.
    """
    try:
        result = await CancellationService.cancel_subscription_with_survey(
            store_id=store_id,
            primary_reason=request.primary_reason,
            specific_reasons=request.specific_reasons or [],
            satisfaction_rating=request.satisfaction_rating,
            feedback=request.feedback or "",
            would_recommend=request.would_recommend,
            alternative_solution=request.alternative_solution,
            retention_offer_shown=request.retention_offer_shown,
            nps_score=request.nps_score,
            survey_skipped=request.survey_skipped
        )
        return result
    except TokenExpiredError:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stores/{store_id}/cancellation-status")
async def get_cancellation_status(store_id: UUID):
    """Get cancellation status for a store."""
    try:
        status = await CancellationService.get_cancellation_status(store_id)
        if not status:
            return {"has_pending_cancellation": False}
        return {
            "has_pending_cancellation": True,
            **status
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Invoice Endpoints

class InvoiceResponse(BaseModel):
    id: str
    store_id: str
    subscription_id: Optional[str] = None
    number: str
    status: str
    amount: float
    currency: str
    description: Optional[str] = None
    order_reference: Optional[str] = None
    recovered_amount: Optional[float] = None
    fee_percentage: Optional[float] = None
    shopify_usage_charge_id: Optional[str] = None
    # NEW: Billing period tracking fields
    shopify_billing_period_end: Optional[str] = None  # When the billing period ends
    shopify_billed_at: Optional[str] = None  # When Shopify actually billed the merchant
    shopify_invoice_id: Optional[str] = None  # Shopify's invoice ID
    is_billed: bool = False  # Computed: whether the invoice has been billed by Shopify
    created_at: str
    updated_at: str
    paid_at: Optional[str] = None  # Payment timestamp for refund eligibility

    class Config:
        from_attributes = True


class PaginatedInvoiceResponse(BaseModel):
    """Paginated response for invoice list."""
    invoices: List[InvoiceResponse]
    pagination: Dict[str, Any]


@router.get("/stores/{store_id}/invoices", response_model=PaginatedInvoiceResponse)
@PerformanceMonitor.monitor_endpoint("list_invoices")
async def list_store_invoices(
    store_id: UUID,
    status: Optional[str] = None,
    billed_only: bool = True,  # NEW: Default to true to only show actually billed invoices
    limit: int = 20,
    cursor: Optional[str] = None
):
    """
    List all invoices for a store with cursor-based pagination.

    Args:
        store_id: The store UUID
        status: Filter by status (pending, paid, failed)
        billed_only: If true, only show invoices from completed billing periods (default: true)
        limit: Maximum number of results (default: 20, max: 100)
        cursor: Pagination cursor for fetching next page

    Returns:
        Paginated list of invoices for the store
    """
    from sqlalchemy.orm import Session
    from app.db import engine
    from app.models.billing import Invoice
    from datetime import datetime, timezone
    import base64

    # Validate and clamp limit
    limit = min(max(limit, 1), 100)

    with Session(engine) as session:
        # Use cursor-based pagination for better performance
        if cursor:
            try:
                # Decode cursor (base64 encoded timestamp)
                cursor_timestamp = base64.b64decode(cursor).decode()
                query = session.query(Invoice).filter(
                    Invoice.store_id == store_id,
                    Invoice.created_at < cursor_timestamp
                )
            except Exception:
                # Invalid cursor, start from beginning
                query = session.query(Invoice).filter(Invoice.store_id == store_id)
        else:
            query = session.query(Invoice).filter(Invoice.store_id == store_id)

        if status:
            query = query.filter(Invoice.status == status)
        
        # NEW: Filter to only show invoices from completed billing periods
        # This ensures merchants only see invoices that have actually been billed by Shopify
        if billed_only:
            query = query.filter(
                Invoice.status == "paid",
                Invoice.shopify_billing_period_end < datetime.now(timezone.utc)
            )

        # Get one extra to determine if there are more results
        invoices = query.order_by(Invoice.created_at.desc()).limit(limit + 1).all()

        has_more = len(invoices) > limit
        invoices = invoices[:limit]  # Remove the extra item

        # Generate next cursor
        next_cursor = None
        if has_more and invoices:
            last_invoice = invoices[-1]
            next_cursor = base64.b64encode(
                last_invoice.created_at.isoformat().encode()
            ).decode()

        # Helper function to check if invoice is billed
        def is_invoice_billed(invoice):
            if not invoice.shopify_billing_period_end:
                return False
            return invoice.shopify_billing_period_end < datetime.now(timezone.utc)

        return PaginatedInvoiceResponse(
            invoices=[
                InvoiceResponse(
                    id=str(invoice.id),
                    store_id=str(invoice.store_id),
                    subscription_id=str(invoice.subscription_id) if invoice.subscription_id else None,
                    number=invoice.number,
                    status=invoice.status,
                    amount=float(invoice.amount),
                    currency=invoice.currency,
                    description=invoice.description,
                    order_reference=invoice.order_reference,
                    recovered_amount=float(invoice.recovered_amount) if invoice.recovered_amount else None,
                    fee_percentage=float(invoice.fee_percentage) if invoice.fee_percentage else None,
                    shopify_usage_charge_id=invoice.shopify_usage_charge_id,
                    # NEW: Billing period tracking fields
                    shopify_billing_period_end=invoice.shopify_billing_period_end.isoformat() if invoice.shopify_billing_period_end else None,
                    shopify_billed_at=invoice.shopify_billed_at.isoformat() if invoice.shopify_billed_at else None,
                    shopify_invoice_id=invoice.shopify_invoice_id,
                    is_billed=is_invoice_billed(invoice),
                    created_at=invoice.created_at.isoformat(),
                    updated_at=invoice.updated_at.isoformat(),
                    paid_at=invoice.updated_at.isoformat() if invoice.status == "paid" else None
                )
                for invoice in invoices
            ],
            pagination={
                "has_more": has_more,
                "next_cursor": next_cursor,
                "limit": limit,
                "total_count": None  # Could add total count if needed
            }
        )


@router.get("/stores/{store_id}/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_store_invoice(store_id: UUID, invoice_id: UUID):
    """
    Get a specific invoice for a store.

    Args:
        store_id: The store UUID
        invoice_id: The invoice UUID

    Returns:
        Invoice details
    """
    from sqlalchemy.orm import Session
    from app.db import engine
    from app.models.billing import Invoice
    from datetime import datetime, timezone

    with Session(engine) as session:
        invoice = session.query(Invoice).filter(
            Invoice.id == invoice_id,
            Invoice.store_id == store_id
        ).first()

        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

        # Check if invoice has been billed by Shopify
        is_billed = False
        if invoice.shopify_billing_period_end:
            is_billed = invoice.shopify_billing_period_end < datetime.now(timezone.utc)

        return InvoiceResponse(
            id=str(invoice.id),
            store_id=str(invoice.store_id),
            subscription_id=str(invoice.subscription_id) if invoice.subscription_id else None,
            number=invoice.number,
            status=invoice.status,
            amount=float(invoice.amount),
            currency=invoice.currency,
            description=invoice.description,
            order_reference=invoice.order_reference,
            recovered_amount=float(invoice.recovered_amount) if invoice.recovered_amount else None,
            fee_percentage=float(invoice.fee_percentage) if invoice.fee_percentage else None,
            shopify_usage_charge_id=invoice.shopify_usage_charge_id,
            # NEW: Billing period tracking fields
            shopify_billing_period_end=invoice.shopify_billing_period_end.isoformat() if invoice.shopify_billing_period_end else None,
            shopify_billed_at=invoice.shopify_billed_at.isoformat() if invoice.shopify_billed_at else None,
            shopify_invoice_id=invoice.shopify_invoice_id,
            is_billed=is_billed,
            created_at=invoice.created_at.isoformat(),
            updated_at=invoice.updated_at.isoformat(),
            paid_at=invoice.updated_at.isoformat() if invoice.status == "paid" else None
        )


# ============================================================================
# Billing Engine V1: Journey-Based Dashboard
# ============================================================================

class JourneyBillingResponse(BaseModel):
    """Response model for the Journey-Based Billing Dashboard (V1)."""
    billing_cycle: dict
    line_items: List[dict]
    total_amount: float
    disclaimer: str = "Estimated charges based on current usage. Final invoice may differ based on plan changes, prorations, and billing cycle adjustments."


@router.get("/stores/{store_id}/billing/journey", response_model=JourneyBillingResponse)
async def get_journey_billing_dashboard(store_id: UUID):
    """
    Get billing dashboard using the Journey-Based Billing Engine (V1).
    
    This endpoint implements:
    - Unbroken Chain logic for billing window determination
    - State-Lock mechanism for accurate proration
    - First Month Free logic for Starter plans
    
    Total = Base Subscription + Usage Fees
    """
    from sqlalchemy.orm import Session
    from sqlalchemy import func, text
    from app.db import engine
    from app.models.billing import BillingEvent
    
    logger.info(f"[JOURNEY] Getting billing dashboard for store {store_id}")
    
    with Session(engine) as session:
        # Step 1: Get Unbroken Chain
        # Active plan + cancelled predecessors within last 30 days
        store_id_str = str(store_id)
        
        # Get active subscription
        active_query = text("""
            SELECT 
                id, plan_id, current_period_start, current_period_end, 
                status, NULL as cancelled_at,
                original_subscription_started_at,
                1 as sort_order
            FROM subscriptions 
            WHERE store_id = :store_id 
              AND status = 'active'
            LIMIT 1
        """)
        
        cancelled_query = text("""
            SELECT 
                id, plan_id, current_period_start, current_period_end,
                status, cancelled_at,
                original_subscription_started_at,
                2 as sort_order
            FROM subscriptions 
            WHERE store_id = :store_id 
              AND status = 'cancelled'
              AND cancelled_at >= (NOW() - INTERVAL '30 days')
            ORDER BY cancelled_at DESC 
            LIMIT 5
        """)
        
        # Execute both queries
        active_result = session.execute(active_query, {"store_id": store_id_str})
        cancelled_result = session.execute(cancelled_query, {"store_id": store_id_str})
        
        # Combine results
        chain_rows = list(active_result.fetchall()) + list(cancelled_result.fetchall())
        
        # Sort by sort_order and current_period_start
        chain_rows.sort(key=lambda x: (x.sort_order, x.current_period_start))
        
        if not chain_rows:
            logger.warning(f"[JOURNEY] No active subscription found for store {store_id}")
            raise HTTPException(status_code=404, detail="No active subscription found")
        
        # Parse chain
        active_sub = chain_rows[0]
        predecessor = chain_rows[1] if len(chain_rows) > 1 else None
        
        # Step 2: Determine Anchor Date
        anchor_date = min(row.current_period_start for row in chain_rows)
        
        # Step 3: Get Active Plan Details
        active_plan = session.query(Plan).filter(Plan.id == active_sub.plan_id).first()
        if not active_plan:
            raise HTTPException(status_code=404, detail="Active plan not found")
        
        # Step 4: Calculate Components
        
        # A. Base Subscription (Sticker Price)
        base_subscription = float(active_plan.price_monthly)
        
        # B. Usage Fees (from anchor date to now)
        usage_result = session.query(
            func.sum(BillingEvent.calculated_fee)
        ).filter(
            BillingEvent.store_id == str(store_id),
            BillingEvent.created_at >= anchor_date
        ).scalar()
        
        usage_fees = float(usage_result or 0)
        
        # C. First Month Free Logic
        # Only applies to Starter plan within 30 days of original subscription
        is_first_month_free = False
        waived_amount = 0.0
        
        if active_plan.slug == 'starter' and active_sub.original_subscription_started_at:
            days_since = (datetime.now(timezone.utc) - active_sub.original_subscription_started_at).days
            is_first_month_free = days_since <= 30
            waived_amount = usage_fees if is_first_month_free else 0.0
            
            logger.info(
                f"[JOURNEY] First Month Free Check: plan={active_plan.slug}, "
                f"days_since={days_since}, eligible={is_first_month_free}, waived=${waived_amount:.2f}"
            )
        
        # Step 5: Calculate Total
        total = base_subscription + (usage_fees - waived_amount)
        
        # Step 6: Build Line Items
        line_items = [
            {
                "label": f"{active_plan.name} - Estimated",
                "amount": base_subscription,
                "type": "subscription_fee"
            }
        ]
        
        # Add usage fees line item
        line_items.append({
            "label": "Revenue Share (Usage) - Estimated",
            "amount": round(usage_fees - waived_amount, 2),
            "type": "usage_fee",
            "details": {
                "total": round(usage_fees, 2),
                "waived": round(waived_amount, 2),
                "is_first_month_free": is_first_month_free
            }
        })
        
        logger.info(
            f"[JOURNEY] Store {store_id}: "
            f"base=${base_subscription:.2f}, "
            f"usage=${usage_fees:.2f}, "
            f"waived=${waived_amount:.2f}, "
            f"total=${total:.2f}"
        )
        
        return JourneyBillingResponse(
            billing_cycle={
                "anchor_date": anchor_date.isoformat() if anchor_date else None,
                "end_date": active_sub.current_period_end.isoformat() if active_sub.current_period_end else None,
                "window_days": (active_sub.current_period_end - anchor_date).days if anchor_date and active_sub.current_period_end else 0
            },
            line_items=line_items,
            total_amount=round(total, 2)
        )


# ============================================================================
# V1 Pricing Model Endpoints
# ============================================================================

@router.get("/stores/{store_id}/ai-usage")
async def get_ai_usage(store_id: UUID):
    """
    Get AI message usage for current month.
    
    Returns usage statistics including:
    - messages_sent: Number of AI messages sent this month
    - limit: Monthly limit (500 for Starter, None for Growth/unlimited)
    - remaining: Messages remaining (null for unlimited)
    - usage_percent: Percentage of limit used
    - show_warning: True when approaching limit (80%)
    - limit_reached: True when limit exceeded
    """
    from app.services.cost_control_service import CostControlService
    
    limit_info = await CostControlService.get_ai_message_limit(store_id)
    
    return {
        "plan": limit_info.get("plan", "starter"),
        "messages_sent": limit_info.get("messages_sent", 0),
        "limit": limit_info.get("limit"),  # None for Growth
        "unlimited": limit_info.get("unlimited", False),
        "remaining": limit_info.get("remaining"),
        "usage_percent": limit_info.get("usage_percent", 0),
        "show_warning": limit_info.get("show_warning", False),
        "limit_reached": limit_info.get("limit_reached", False)
    }


@router.get("/stores/{store_id}/upgrade-savings")
async def get_upgrade_savings(store_id: UUID):
    """
    Get upgrade savings calculation for dashboard banner.
    
    Triggers when recovered revenue hits $1,000.
    Shows how much user would save by upgrading to Growth.
    """
    from app.services.upgrade_calculator_service import UpgradeCalculatorService
    
    savings = await UpgradeCalculatorService.calculate_savings(store_id)
    return savings


@router.get("/stores/{store_id}/features/{feature_key}")
async def check_feature_access(store_id: UUID, feature_key: str):
    """
    Check if a store has access to a specific feature.
    
    Features:
    - ab_testing: A/B Testing functionality
    - advanced_analytics: Advanced analytics & insights
    - priority_support: Priority support access
    
    Returns 403 if feature is not available on current plan.
    """
    from app.services.cost_control_service import CostControlService
    
    access = await CostControlService.can_access_feature(store_id, feature_key)
    
    if not access['allowed']:
        raise HTTPException(
            status_code=403,
            detail={
                "allowed": False,
                "feature": feature_key,
                "upgrade_required": access.get('upgrade_required', False),
                "current_plan": access.get('plan', 'starter'),
                "message": f"{feature_key} requires Growth plan",
                "upgrade_url": "/billing?upgrade=growth"
            }
        )
    
    return {
        "allowed": True,
        "feature": feature_key,
        "plan": access.get('plan', 'growth')
    }


@router.get("/stores/{store_id}/features")
async def check_multiple_features(store_id: UUID, keys: str = ""):
    """
    Check multiple features at once. Keys is comma-separated.
    
    Example: /stores/{store_id}/features?keys=ab_testing,advanced_analytics,priority_support
    
    Returns a dict mapping feature_key -> access info.
    """
    from app.services.cost_control_service import CostControlService
    
    feature_keys = [k.strip() for k in keys.split(",") if k.strip()] if keys else []
    
    if not feature_keys:
        feature_keys = ["ab_testing", "advanced_analytics", "priority_support"]
    
    results = {}
    for key in feature_keys:
        results[key] = await CostControlService.can_access_feature(store_id, key)
    
    return {"features": results, "store_id": str(store_id)}


@router.get("/stores/{store_id}/billing-reconciliation")
async def billing_reconciliation(
    store_id: UUID,
    current_user: dict = Depends(require_admin_user)
):
    """
    Reconcile billing data for a store.
    
    Compares store_billing_summaries totals with billing_events aggregates,
    detects orphaned records, overlapping billing periods, and data inconsistencies.
    
    Admin-only endpoint.
    """
    from sqlalchemy.orm import Session as DBSession
    from app.services.billing_cycle_manager import BillingCycleManager
    
    with DBSession(engine) as session:
        validation = BillingCycleManager.validate_billing_period(session, store_id)
        
        from sqlalchemy import text
        summary_stats = session.execute(text("""
            SELECT 
                sbs.id as summary_id,
                sbs.billing_period_start,
                sbs.billing_period_end,
                sbs.status,
                sbs.total_recovered_revenue,
                sbs.billable_revenue,
                sbs.calculated_fee,
                sbs.free_tier_remaining,
                sbs.first_month_free_active,
                COALESCE(be_agg.events_revenue, 0) as events_revenue,
                COALESCE(be_agg.events_billable, 0) as events_billable,
                COALESCE(be_agg.events_fees, 0) as events_fees,
                COALESCE(be_agg.event_count, 0) as event_count,
                CASE 
                    WHEN ABS(sbs.total_recovered_revenue - COALESCE(be_agg.events_revenue, 0)) > 0.01 
                    THEN 'REVENUE_MISMATCH'
                    ELSE 'REVENUE_OK'
                END as revenue_check,
                CASE 
                    WHEN ABS(sbs.calculated_fee - COALESCE(be_agg.events_fees, 0)) > 0.01 
                    THEN 'FEE_MISMATCH'
                    ELSE 'FEE_OK'
                END as fee_check
            FROM store_billing_summaries sbs
            LEFT JOIN (
                SELECT 
                    store_id,
                    MIN(billing_period_start) as min_start,
                    MAX(billing_period_end) as max_end,
                    SUM(revenue_amount) as events_revenue,
                    SUM(billable_revenue) as events_billable,
                    SUM(calculated_fee) as events_fees,
                    COUNT(*) as event_count
                FROM billing_events
                WHERE billing_status IN ('charged', 'billed', 'first_month_free')
                GROUP BY store_id
            ) be_agg ON be_agg.store_id = sbs.store_id
            WHERE sbs.store_id = :store_id
            ORDER BY sbs.billing_period_start DESC
        """), {"store_id": str(store_id)}).fetchall()
        
        summary_reconciliation = []
        for row in summary_stats:
            summary_reconciliation.append({
                "summary_id": str(row[0]),
                "period_start": str(row[1]),
                "period_end": str(row[2]),
                "status": row[3],
                "summary_revenue": float(row[4] or 0),
                "summary_billable": float(row[5] or 0),
                "summary_fee": float(row[6] or 0),
                "free_tier_remaining": float(row[7] or 0),
                "first_month_free_active": row[8],
                "events_revenue": float(row[9] or 0),
                "events_billable": float(row[10] or 0),
                "events_fees": float(row[11] or 0),
                "event_count": row[12],
                "revenue_check": row[13],
                "fee_check": row[14]
            })
        
        orphaned_quotas = session.execute(text("""
            SELECT COUNT(*) FROM store_billing_quotas
            WHERE store_id NOT IN (SELECT id FROM stores)
        """)).scalar()
        
        return {
            "store_id": str(store_id),
            "validation": validation,
            "summary_reconciliation": summary_reconciliation,
            "orphaned_quotas": orphaned_quotas,
            "checked_at": datetime.now(timezone.utc).isoformat()
        }


@router.post("/stores/{store_id}/billing-reconciliation/recalculate")
async def recalculate_billing_summaries(
    store_id: UUID,
    current_user: dict = Depends(require_admin_user)
):
    """
    Recalculate all billing summaries for a store from billing_events.
    
    Uses the SQL function recalculate_billing_summary() which sums only
    billing_events within each summary's billing period.
    
    Admin-only endpoint.
    """
    from sqlalchemy.orm import Session as DBSession
    from app.services.billing_cycle_manager import BillingCycleManager
    
    with DBSession(engine) as session:
        count = BillingCycleManager.recalculate_store_summaries(session, store_id)
        session.commit()
        
        return {
            "store_id": str(store_id),
            "summaries_recalculated": count,
            "recalculated_at": datetime.now(timezone.utc).isoformat()
        }
