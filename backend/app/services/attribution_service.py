"""Attribution Service with Shopify Billing Integration

Handles last-touch attribution with 7-day window and calls Shopify API for billing.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from app.db import engine
from app.models.billing import BillingEvent, Subscription, Invoice, Plan
from app.models.multitenancy import Store
from app.services.shopify_billing_service import ShopifyBillingService
import logging

logger = logging.getLogger(__name__)


def generate_invoice_number(store_id: UUID, session: Session) -> str:
    store_short = str(store_id)[:8].upper()
    from app.services.metrics_aggregation_service import _get_store_timezone, utc_to_store_date
    store_tz_name = _get_store_timezone(store_id, session)
    store_today = utc_to_store_date(datetime.now(timezone.utc), store_tz_name)
    timestamp = store_today.strftime("%Y%m%d")

    count_result = session.execute(
        text("""
            SELECT COUNT(*) FROM invoices
            WHERE store_id = :store_id
            AND (created_at AT TIME ZONE :tz)::date = :store_date
        """),
        {"store_id": str(store_id), "tz": store_tz_name, "store_date": store_today}
    )
    sequence = count_result.scalar() + 1

    return f"INV-{store_short}-{timestamp}-{sequence:04d}"


class AttributionService:
    """
    Revenue Attribution Service with Shopify Billing
    
    Implements last-touch attribution model with 7-day conversion window.
    Calls Shopify API to charge usage fees after attribution.
    """
    
    ATTRIBUTION_WINDOW_DAYS = 7
    
    @staticmethod
    async def attribute_order_to_message(order_id: str, store_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Attribute an order to the last AI message and charge via Shopify.
        
        Flow:
        1. Find the customer who made the order
        2. Look for AI messages sent to this customer in last 7 days before order
        3. Attribute to the LAST message (last-touch attribution)
        4. Create billing_event record with status="pending"
        5. Call Shopify API to charge the fee
        6. Update billing_event status to "billed" or "failed"
        
        Args:
            order_id: The external order ID from Shopify (e.g., "6876175794433")
            store_id: The store the order belongs to
            
        Returns:
            Attribution record details or None if no attribution possible
        """
        billing_event_id = None
        _billing_status = None
        _revenue_amount = 0.0
        _billable_revenue = 0.0
        _calculated_fee = 0.0
        _free_tier_used = 0.0
        _message_id = None
        _customer_uuid = None
        _plan_slug = None
        _invoice_id = None
        _invoice_number = None
        _shopify_charge_result = None

        _has_active_billing = True
        with Session(engine) as ensure_session:
            try:
                from app.services.billing_cycle_manager import BillingCycleManager
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    _has_active_billing = False
                ensure_session.commit()
            except Exception as e:
                logger.warning(f"Failed to ensure fresh billing period for store {store_id}: {e}")
                ensure_session.rollback()

        with Session(engine) as session:
            try:
                order_result = session.execute(
                    text("""
                        SELECT o.id, o.customer_id, o.total_amount, o.ordered_at, 
                               c.id as customer_uuid, c.email as customer_email
                        FROM orders o
                        JOIN customers c ON o.customer_id = c.id
                        WHERE o.external_order_id = :order_id AND o.store_id = :store_id
                    """),
                    {"order_id": order_id, "store_id": str(store_id)}
                )
                order_row = order_result.fetchone()
                
                if not order_row:
                    logger.warning(f"Order {order_id} not found for attribution")
                    return None
                
                order_uuid, customer_id, total_amount, ordered_at, customer_uuid, customer_email = order_row
                
                # Calculate attribution window start (7 days before order)
                attribution_window_start = ordered_at - timedelta(days=AttributionService.ATTRIBUTION_WINDOW_DAYS)
                
                # Find last CLICKED message sent to this customer before the order
                message_result = session.execute(
                    text("""
                        SELECT m.id, m.sent_at, m.clicked_at, m.decision_id, d.decision_type, d.campaign_type
                        FROM messages m
                        LEFT JOIN ai_decisions d ON m.decision_id = d.id
                        WHERE m.customer_id = :customer_id
                        AND m.store_id = :store_id
                        AND m.clicked_at IS NOT NULL
                        AND m.clicked_at < :ordered_at
                        AND m.clicked_at >= :window_start
                        AND m.status = 'clicked'
                        ORDER BY m.clicked_at DESC
                        LIMIT 1
                    """),
                    {
                        "customer_id": str(customer_uuid),
                        "store_id": str(store_id),
                        "ordered_at": ordered_at,
                        "window_start": attribution_window_start
                    }
                )
                message_row = message_result.fetchone()
                
                if not message_row:
                    logger.info(f"No valid click attribution for order {order_id}")
                    return None
                
                message_id, message_sent_at, clicked_at, decision_id, decision_type, campaign_type = message_row
                
                # Get store's subscription info for billing
                # Note: Exclude paused subscriptions (pause_start is not null and pause_end is null or in the future)
                # Use current_period_start instead of created_at to properly handle plan switches
                store_result = session.execute(
                    text("""
                        SELECT s.tenant_id, sub.id as subscription_id, sub.plan_id, p.slug as plan_slug,
                               p.revenue_share_percentage, p.price_monthly, p.first_month_free,
                               sub.current_period_start, sub.current_period_end,
                               sub.original_subscription_started_at,
                               sub.shopify_line_item_id
                        FROM stores s
                        LEFT JOIN subscriptions sub ON s.id = sub.store_id
                            AND sub.status = 'active'
                            AND (sub.pause_start IS NULL OR (sub.pause_end IS NOT NULL AND sub.pause_end <= NOW()))
                        LEFT JOIN plans p ON sub.plan_id = p.id
                        WHERE s.id = :store_id
                    """),
                    {"store_id": str(store_id)}
                )
                store_row = store_result.fetchone()

                if not store_row:
                    logger.error(f"Store {store_id} not found for billing")
                    return None

                tenant_id, subscription_id, plan_id, plan_slug, fee_percentage, price_monthly, first_month_free, current_period_start, current_period_end, original_subscription_started_at, shopify_line_item_id = store_row
                
                # Use defaults if no subscription found (defaults to Starter)
                if not plan_slug:
                    plan_slug = "starter"
                    fee_percentage = 2.5
                    price_monthly = 0.0
                    first_month_free = True
                
                # Calculate fee with free tier and first month free logic
                revenue_amount = float(total_amount)
                
                # Skip zero or negative revenue orders
                if revenue_amount <= 0:
                    logger.info(f"Skipping attribution for order {order_id} with zero or negative revenue: {revenue_amount}")
                    return None
                
                # Get current free tier remaining from billing summary
                free_tier_remaining = await AttributionService._get_free_tier_remaining(store_id, session)
                
                # Priority 1: Apply Free Tier (first $200 of revenue)
                free_tier_used = min(revenue_amount, free_tier_remaining)
                remaining_revenue_after_free_tier = revenue_amount - free_tier_used
                
                # Priority 2: Check First Month Free (for Starter plan)
                is_first_month_free = False
                if first_month_free:
                    period_start = original_subscription_started_at or current_period_start
                    
                    if period_start:
                        now = datetime.now(timezone.utc)
                        if period_start.tzinfo is None:
                            period_start = period_start.replace(tzinfo=timezone.utc)
                        days_since_period_start = (now - period_start).days
                        is_first_month_free = days_since_period_start <= 30
                
                # Calculate fee based on priority rules
                if free_tier_used > 0 and remaining_revenue_after_free_tier <= 0:
                    # All revenue covered by free tier
                    billing_status = "free_tier"
                    calculated_fee = 0.0
                    should_charge_shopify = False
                    billable_revenue = 0.0
                elif is_first_month_free:
                    # First month free applies to all revenue (including beyond free tier)
                    # IMPORTANT: First month free should NOT consume free tier
                    billing_status = "first_month_free"
                    calculated_fee = 0.0
                    should_charge_shopify = False
                    billable_revenue = 0.0
                    free_tier_used = 0.0  # Reset to preserve free tier for future use
                elif remaining_revenue_after_free_tier > 0:
                    # Normal fee calculation on revenue after free tier
                    calculated_fee = (remaining_revenue_after_free_tier * float(fee_percentage)) / 100.0
                    billing_status = "pending"  # Will be updated after Shopify API call
                    should_charge_shopify = True
                    billable_revenue = remaining_revenue_after_free_tier
                else:
                    billing_status = "no_fee"
                    calculated_fee = 0.0
                    should_charge_shopify = False
                    billable_revenue = 0.0
                
                # Ensure UUID fields are proper UUID objects
                if isinstance(order_uuid, str):
                    order_uuid = UUID(order_uuid)
                if isinstance(message_id, str):
                    message_id = UUID(message_id)
                
                # Check if billing event already exists (with row lock to prevent race conditions)
                existing_billing = session.execute(
                    text("SELECT 1 FROM billing_events WHERE order_id = :order_id FOR UPDATE"),
                    {"order_id": str(order_uuid)}
                ).fetchone()
                
                if existing_billing:
                    logger.info(f"Billing event for order {order_uuid} already exists, skipping")
                    session.commit()
                    return None
                
                # Create billing event with pending status
                billing_event = BillingEvent(
                    tenant_id=tenant_id or store_id,
                    store_id=store_id,
                    order_id=order_uuid,
                    message_id=message_id if message_id else None,
                    revenue_amount=revenue_amount,
                    fee_percentage=float(fee_percentage),
                    calculated_fee=calculated_fee,
                    free_tier_used=free_tier_used,
                    billable_revenue=billable_revenue,
                    plan_type=plan_slug,
                    plan_id=plan_id,
                    attribution_window_days=AttributionService.ATTRIBUTION_WINDOW_DAYS,
                    billing_status=billing_status,
                    billed_at=datetime.now(timezone.utc) if not should_charge_shopify else None,
                    ordered_at=ordered_at,
                    created_at=datetime.now(timezone.utc)
                )

                session.add(billing_event)
                session.flush()

                if billing_event.plan_id:
                    actual_plan = session.query(Plan).filter(Plan.id == billing_event.plan_id).first()
                    if actual_plan and billing_event.plan_type != actual_plan.slug:
                        logger.warning(
                            f"Plan type drift detected for billing event {billing_event.id}: "
                            f"plan_type='{billing_event.plan_type}' vs plan.slug='{actual_plan.slug}'. Correcting."
                        )
                        billing_event.plan_type = actual_plan.slug

                # Create invoice for this billing event (for merchant refund support)
                # Only create invoice if there's an actual fee or it's first month free
                invoice = None
                shopify_usage_charge_id = None
                if billing_status in ["pending", "first_month_free"]:
                    invoice_status = "paid" if billing_status == "first_month_free" else "pending"
                    invoice = Invoice(
                        store_id=store_id,
                        subscription_id=subscription_id if subscription_id else None,
                        number=generate_invoice_number(store_id, session),
                        status=invoice_status,
                        amount=calculated_fee,
                        currency="USD",
                        description=f"Revenue share fee ({fee_percentage}%) - Order {order_id}",
                        order_reference=str(order_id),
                        recovered_amount=revenue_amount,
                        fee_percentage=fee_percentage,
                        shopify_billing_period_end=current_period_end,  # NEW: Set billing period end
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc)
                    )
                    session.add(invoice)
                    session.flush()  # Flush to get invoice.id

                    # Link billing event to invoice
                    billing_event.invoice_id = invoice.id
                    session.add(billing_event)
                    session.flush()

                session.flush()

                # Call Shopify API to charge if needed (use savepoint for independent failure handling)
                shopify_charge_result = None
                if should_charge_shopify and calculated_fee > 0:
                    if not shopify_line_item_id:
                        logger.error(f"No shopify_line_item_id found for store {store_id}, cannot charge")
                        billing_event.billing_status = "failed"
                        billing_event.billed_at = datetime.now(timezone.utc)
                        if invoice:
                            invoice.status = "failed"
                            invoice.updated_at = datetime.now(timezone.utc)
                    else:
                        try:
                            logger.info(f"Charging Shopify for order {order_id}, fee: ${calculated_fee:.2f}")

                            charge_result = await ShopifyBillingService.create_app_usage_record(
                                store_id=store_id,
                                description=f"Revenue share fee ({fee_percentage}%) - Order {order_id}",
                                price=calculated_fee,
                                reference=str(billing_event.id)
                            )

                            if charge_result.get("success"):
                                billing_event.billing_status = "billed"
                                billing_event.billed_at = datetime.now(timezone.utc)
                                billing_event.shopify_usage_charge_id = charge_result.get("usage_record_id")
                                shopify_usage_charge_id = charge_result.get("usage_record_id")
                                shopify_charge_result = {
                                    "success": True,
                                    "usage_record_id": charge_result.get("usage_record_id"),
                                    "price": charge_result.get("price"),
                                    "currency": charge_result.get("currency")
                                }
                                logger.info(f"Successfully charged Shopify for order {order_id}")

                                if invoice:
                                    invoice.status = "paid"
                                    invoice.shopify_usage_charge_id = charge_result.get("usage_record_id")
                                    invoice.updated_at = datetime.now(timezone.utc)
                                    session.add(invoice)
                            else:
                                billing_event.billing_status = "failed"
                                billing_event.billed_at = datetime.now(timezone.utc)
                                shopify_charge_result = {
                                    "success": False,
                                    "error": charge_result.get("error", "Unknown error")
                                }
                                logger.error(f"Failed to charge Shopify for order {order_id}: {charge_result.get('error')}")

                                if invoice:
                                    invoice.status = "failed"
                                    invoice.updated_at = datetime.now(timezone.utc)
                                    session.add(invoice)

                        except Exception as e:
                            logger.error(f"Error calling Shopify billing API for order {order_id}: {str(e)}")
                            billing_event.billing_status = "failed"
                            billing_event.billed_at = datetime.now(timezone.utc)
                            if invoice:
                                invoice.status = "failed"
                                invoice.updated_at = datetime.now(timezone.utc)
                                session.add(invoice)
                            shopify_charge_result = {
                                "success": False,
                                "error": str(e)
                            }
                
                # Create revenue_attribution record for analytics
                existing_attribution = session.execute(
                    text("SELECT 1 FROM revenue_attributions WHERE order_id = :order_id"),
                    {"order_id": str(order_uuid)}
                ).fetchone()
                
                if not existing_attribution:
                    try:
                        attribution_reason = f"last_ai_touch: message clicked at {clicked_at}"
                        session.execute(
                            text("""
                                INSERT INTO revenue_attributions 
                                (order_id, message_id, customer_id, store_id, attributed_amount, 
                                 attribution_model, attribution_window_days, attribution_reason, 
                                 is_billable, attributed_at)
                                VALUES 
                                (:order_id, :message_id, :customer_id, :store_id, :attributed_amount, 
                                 :attribution_model, :attribution_window_days, :attribution_reason, 
                                 :is_billable, NOW())
                            """),
                            {
                                "order_id": str(order_uuid),
                                "message_id": str(message_id) if message_id else None,
                                "customer_id": str(customer_uuid),
                                "store_id": str(store_id),
                                "attributed_amount": revenue_amount,
                                "attribution_model": "last_ai_touch",
                                "attribution_window_days": AttributionService.ATTRIBUTION_WINDOW_DAYS,
                                "attribution_reason": attribution_reason,
                                "is_billable": True
                            }
                        )
                    except Exception as e:
                        logger.warning(f"Could not insert revenue_attribution: {e}")
                
                # Single commit for all core billing data (billing_event, invoice, ai_decisions, revenue_attribution)
                session.commit()
                
                billing_event_id = billing_event.id
                _billing_status = billing_event.billing_status
                _revenue_amount = revenue_amount
                _billable_revenue = billable_revenue
                _calculated_fee = calculated_fee
                _free_tier_used = free_tier_used
                _message_id = message_id
                _customer_uuid = customer_uuid
                _plan_slug = plan_slug
                _invoice_id = invoice.id if invoice else None
                _invoice_number = invoice.number if invoice else None
                _shopify_charge_result = shopify_charge_result
                _ordered_at = ordered_at
                
                logger.info(f"Order {order_id} attributed to message {message_id}. "
                           f"Revenue: ${revenue_amount:.2f}, Fee: ${calculated_fee:.2f}, "
                           f"Status: {_billing_status}, "
                           f"Invoice: {_invoice_number or 'N/A'}, "
                           f"billing_event_id: {billing_event_id}")
                
            except Exception as e:
                session.rollback()
                logger.error(f"Error attributing order {order_id}: {e}", exc_info=True)
                return None

        if not billing_event_id:
            return None

        logger.info(f"[ATTRIBUTION] Phase 2 starting for billing_event {billing_event_id}, "
                    f"billing_status={_billing_status}, store_id={store_id}")

        successful_billing_statuses = ["billed", "charged", "first_month_free", "no_fee"]
        should_update_aggregates = _billing_status in successful_billing_statuses and _has_active_billing

        if should_update_aggregates:
            metrics_updated = False
            revenue_updated = False

            try:
                from app.services.metrics_aggregation_service import MetricsAggregationService, utc_to_store_date, _get_store_timezone
                from datetime import date
                from decimal import Decimal

                with Session(engine) as tz_session:
                    store_tz_name = _get_store_timezone(store_id, tz_session)
                    store_date = utc_to_store_date(_ordered_at, store_tz_name)

                logger.info(f"[ATTRIBUTION] Calling add_revenue_sync for billing_event {billing_event_id}, "
                           f"revenue={_revenue_amount}, billable={_billable_revenue}, fee={_calculated_fee}, "
                           f"store_date={store_date} (store_tz={store_tz_name})")
                MetricsAggregationService.add_revenue_sync(
                    store_id=store_id,
                    target_date=store_date,
                    revenue_amount=Decimal(str(_revenue_amount)),
                    billable_amount=Decimal(str(_billable_revenue)),
                    fee_amount=Decimal(str(_calculated_fee))
                )
                metrics_updated = True
                logger.info(f"[ATTRIBUTION] add_revenue_sync succeeded for billing_event {billing_event_id}")
            except Exception as metrics_e:
                logger.error(f"CRITICAL: Failed to update daily metrics for billing_event {billing_event_id}: {metrics_e}", exc_info=True)

            try:
                from app.services.cost_control_service import CostControlService

                logger.info(f"[ATTRIBUTION] Calling update_recovered_revenue_sync for billing_event {billing_event_id}, "
                           f"revenue={_revenue_amount}, free_tier_used={_free_tier_used}")
                CostControlService.update_recovered_revenue_sync(
                    store_id=store_id,
                    revenue_amount=float(_revenue_amount),
                    free_tier_used=_free_tier_used,
                    billable_revenue=_billable_revenue,
                    calculated_fee=_calculated_fee
                )
                revenue_updated = True
                logger.info(f"[ATTRIBUTION] update_recovered_revenue_sync succeeded for billing_event {billing_event_id}")
            except Exception as revenue_e:
                logger.error(f"CRITICAL: Failed to update recovered revenue for billing_event {billing_event_id}: {revenue_e}", exc_info=True)

            try:
                with Session(engine) as flag_session:
                    billing_event_flag = flag_session.query(BillingEvent).get(billing_event_id)
                    if billing_event_flag:
                        billing_event_flag.metrics_updated = metrics_updated or revenue_updated
                        flag_session.commit()
                        logger.info(f"[ATTRIBUTION] Metrics updated flag set to {billing_event_flag.metrics_updated} "
                                   f"for billing_event {billing_event_id}")
            except Exception as flag_e:
                logger.error(f"Failed to update metrics_updated flag for billing_event {billing_event_id}: {flag_e}", exc_info=True)
        else:
            logger.info(f"[ATTRIBUTION] Skipping aggregate updates for billing_event {billing_event_id} - "
                       f"billing status is '{_billing_status}', will be updated on retry success")

        return {
            "order_id": str(order_id),
            "message_id": str(_message_id),
            "customer_id": str(_customer_uuid),
            "revenue_amount": _revenue_amount,
            "calculated_fee": _calculated_fee,
            "plan_type": _plan_slug,
            "attribution_window_days": AttributionService.ATTRIBUTION_WINDOW_DAYS,
            "billing_status": _billing_status,
            "invoice_id": str(_invoice_id) if _invoice_id else None,
            "invoice_number": _invoice_number,
            "shopify_charge": _shopify_charge_result,
            "attributed_at": datetime.now(timezone.utc).isoformat()
        }

    @staticmethod
    async def get_first_month_free_status(store_id: UUID, session: Session = None) -> dict:
        """
        Check if store is in first month free period.
        
        Starter plan: First month (30 days) is completely free.
        
        Args:
            store_id: The store to check
            session: Optional existing database session
            
        Returns:
            Dict with first_month_free status and days remaining
        """
        close_session = False
        if session is None:
            session = Session(engine)
            close_session = True
        
        try:
            # Get store's subscription info
            # Use current_period_start instead of created_at to properly handle plan switches
            # When a user switches plans, current_period_start is reset to the current time
            store_result = session.execute(
                text("""
                    SELECT p.slug, p.first_month_free, sub.current_period_start,
                           EXISTS(SELECT 1 FROM subscriptions s2 WHERE s2.store_id = s.id) AS has_subscription
                    FROM stores s
                    LEFT JOIN subscriptions sub ON s.id = sub.store_id AND sub.status = 'active'
                    LEFT JOIN plans p ON sub.plan_id = p.id
                    WHERE s.id = :store_id
                """),
                {"store_id": str(store_id)}
            )
            store_row = store_result.fetchone()
            
            if not store_row:
                # Default to Starter with first month free
                return {
                    "first_month_free": True,
                    "days_remaining": 30,
                    "plan": "starter"
                }
            
            plan_slug, first_month_free, period_start, has_subscription = store_row
            
            # Default to starter if no plan
            if not plan_slug:
                if has_subscription:
                    return {
                        "first_month_free": False,
                        "days_remaining": 0,
                        "plan": "starter",
                        "subscription_started": None
                    }
                plan_slug = "starter"
                first_month_free = True
            
            # Check if first month free applies
            is_first_month_free = False
            days_remaining = 0
            
            if first_month_free and period_start:
                days_since_period_start = (datetime.now(timezone.utc) - period_start).days
                is_first_month_free = days_since_period_start <= 30
                days_remaining = max(0, 30 - days_since_period_start)
            
            return {
                "first_month_free": is_first_month_free,
                "days_remaining": days_remaining,
                "plan": plan_slug,
                "subscription_started": period_start.isoformat() if period_start else None
            }
            
        finally:
            if close_session:
                session.close()

    @staticmethod
    async def get_attribution_summary(store_id: UUID, period: str = "month") -> Dict[str, Any]:
        """
        Get attribution summary for a store.
        
        Args:
            store_id: The store to get summary for
            period: 'day', 'week', 'month', or 'year'
            
        Returns:
            Summary of attributed revenue and fees
        """
        with Session(engine) as session:
            # Calculate date range
            now = datetime.now(timezone.utc)
            if period == "day":
                start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif period == "week":
                start_date = now - timedelta(days=7)
            elif period == "month":
                start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            elif period == "year":
                start_date = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            else:
                start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            
            # Get summary statistics
            summary_result = session.execute(
                text("""
                    SELECT 
                        COUNT(*) as total_orders,
                        SUM(revenue_amount) as total_revenue,
                        SUM(calculated_fee) as total_fees,
                        AVG(fee_percentage) as avg_fee_percentage,
                        COUNT(CASE WHEN billing_status = 'first_month_free' THEN 1 END) as free_tier_orders
                    FROM billing_events
                    WHERE store_id = :store_id
                    AND created_at >= :start_date
                """),
                {
                    "store_id": str(store_id),
                    "start_date": start_date
                }
            )
            summary_row = summary_result.fetchone()
            
            if not summary_row:
                return {
                    "period": period,
                    "total_orders": 0,
                    "total_revenue": 0.0,
                    "total_fees": 0.0,
                    "free_tier_orders": 0,
                    "remaining_free_tier": await AttributionService.get_remaining_free_tier(store_id)
                }
            
            total_orders, total_revenue, total_fees, avg_fee_percentage, free_tier_orders = summary_row
            
            return {
                "period": period,
                "start_date": start_date.isoformat(),
                "end_date": now.isoformat(),
                "total_orders": int(total_orders or 0),
                "total_revenue": float(total_revenue or 0.0),
                "total_fees": float(total_fees or 0.0),
                "avg_fee_percentage": float(avg_fee_percentage or 0.0),
                "free_tier_orders": int(free_tier_orders or 0),
                "remaining_free_tier": await AttributionService.get_remaining_free_tier(store_id)
            }

    @staticmethod
    async def get_remaining_free_tier(store_id: UUID) -> float:
        """
        Get remaining free tier amount for a store.
        
        Uses store_billing_summaries as the single source of truth,
        consistent with _get_free_tier_remaining() used during attribution.
        
        For Starter plan: Returns remaining amount of the $200 monthly free tier.
        For Growth plan: Returns 0 (no free tier).
        
        Args:
            store_id: The store to check
            
        Returns:
            Remaining free tier amount in USD
        """
        with Session(engine) as ensure_session:
            from app.services.billing_cycle_manager import BillingCycleManager
            result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
            ensure_session.commit()
            if result is None:
                return 0.0

        with Session(engine) as session:
            return await AttributionService._get_free_tier_remaining(store_id, session)

    @staticmethod
    async def _get_free_tier_remaining(store_id: UUID, session: Session) -> float:
        """Get remaining free tier from store_billing_summaries for current month.
        
        Uses plain SELECT without FOR UPDATE to avoid lock contention.
        The free tier value is read-only here; actual updates are done via
        atomic SQL UPDATEs in CostControlService to prevent lost updates.
        
        Args:
            store_id: The store UUID
            session: Database session
            
        Returns:
            Remaining free tier amount (0.0 for Growth plan or if no summary exists)
        """
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == 'active'
        ).first()

        open_summary = session.execute(
            text("""
                SELECT free_tier_remaining 
                FROM store_billing_summaries 
                WHERE store_id = :store_id 
                AND status = 'open'
                ORDER BY created_at DESC
                LIMIT 1
            """),
            {"store_id": str(store_id)}
        ).fetchone()

        if open_summary and open_summary[0] is not None:
            return float(open_summary[0])

        if not subscription:
            return 0.0

        plan = session.query(Plan).filter(
            Plan.id == subscription.plan_id
        ).first() if subscription.plan_id else None

        if plan and plan.has_free_tier:
            return float(plan.free_tier_amount)

        return 0.0

    @staticmethod
    async def process_pending_orders() -> Dict[str, Any]:
        """
        Batch process orders that haven't been attributed yet.
        Useful for backfilling or periodic attribution runs.
        
        Returns:
            Summary of processed orders
        """
        with Session(engine) as session:
            # Find orders without attribution (last 30 days)
            thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
            
            orders_result = session.execute(
                text("""
                    SELECT o.id, o.store_id
                    FROM orders o
                    LEFT JOIN billing_events be ON o.id = be.order_id
                    WHERE be.id IS NULL
                    AND o.ordered_at >= :thirty_days_ago
                    AND o.ordered_at <= NOW() - INTERVAL '1 hour'
                    LIMIT 100
                """),
                {"thirty_days_ago": thirty_days_ago}
            )
            
            orders_to_process = orders_result.fetchall()
            
            processed = 0
            attributed = 0
            errors = 0
            
            skipped_stores = set()
            
            for order_row in orders_to_process:
                try:
                    order_id, store_id = order_row
                    
                    if str(store_id) in skipped_stores:
                        continue
                    
                    sub_result = session.query(Subscription).filter(
                        Subscription.store_id == store_id
                    ).order_by(Subscription.created_at.desc()).first()
                    
                    if sub_result and sub_result.status in ("cancelled", "expired"):
                        logger.info(f"Skipping pending order processing for store {store_id}: subscription status is {sub_result.status}")
                        skipped_stores.add(str(store_id))
                        continue
                    
                    result = await AttributionService.attribute_order_to_message(
                        order_id, store_id
                    )
                    processed += 1
                    if result:
                        attributed += 1
                except Exception as e:
                    logger.error(f"Error processing order {order_id}: {str(e)}")
                    errors += 1
            
            return {
                "processed": processed,
                "attributed": attributed,
                "errors": errors,
                "processed_at": datetime.now(timezone.utc).isoformat()
            }
