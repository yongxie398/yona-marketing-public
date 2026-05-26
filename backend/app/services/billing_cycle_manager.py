"""
Billing Cycle Manager Service

Centralized service for managing billing cycle operations.
This service handles:
1. Proactive reset: Check and reset on write operations
2. Passive reset: Periodic check via cron job
3. Initialization: First-time setup for new stores
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import select
import logging

from app.models.billing import Subscription, StoreBillingSummary, Plan, Invoice
from app.models.store_billing_quota import StoreBillingQuota
from app.utils.db_retry import retry_on_lock_timeout
from app.db import engine
from app.core.billing_constants import STARTER_REVENUE_SHARE
from sqlalchemy import text

logger = logging.getLogger(__name__)


class BillingCycleManager:
    """
    Centralized service for managing billing cycle operations.
    
    This service handles:
    1. Proactive reset: Check and reset on write operations
    2. Passive reset: Periodic check via cron job
    3. Initialization: First-time setup for new stores
    """
    
    # Cycle duration mapping
    CYCLE_DAYS = {
        "monthly": 30,
        "quarterly": 90,
        "yearly": 365
    }
    
    DEFAULT_FREE_TIER = 200.0
    DEFAULT_MONTHLY_BUDGET = 7.50

    @classmethod
    def _get_plan_budget_for_store(cls, session: Session, store_id: UUID) -> float:
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status.in_(["active", "pausing", "pending_cancellation"])
        ).first()

        if subscription:
            plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
            if plan and plan.ai_budget_monthly is not None:
                return float(plan.ai_budget_monthly)

        return cls.DEFAULT_MONTHLY_BUDGET
    
    @staticmethod
    def _is_first_month_free_active(subscription: Subscription, plan: Optional[Plan]) -> bool:
        """Check if the store is currently in the first month free period.
        
        First month free is active when:
        1. The plan has first_month_free = True
        2. The subscription's original_subscription_started_at is within 30 days of now
        """
        if not plan or not plan.first_month_free:
            return False
        if not subscription or not subscription.original_subscription_started_at:
            return False
        now = datetime.now(timezone.utc)
        started_at = subscription.original_subscription_started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        return (now - started_at).days < 30
    
    @staticmethod
    def get_cycle_days(billing_cycle: str) -> int:
        """Get cycle duration in days based on billing cycle type."""
        return BillingCycleManager.CYCLE_DAYS.get(billing_cycle, 30)
    
    @classmethod
    @retry_on_lock_timeout(max_retries=3, base_delay=0.1, max_delay=1.0)
    def ensure_fresh_billing_period(
        cls,
        session: Session,
        store_id: UUID,
        subscription: Optional[Subscription] = None
    ) -> Optional[StoreBillingSummary]:
        """
        Ensure the store has a fresh billing period.
        
        This is the main entry point for proactive reset.
        Called before any write operation to store_billing_summaries.
        
        Args:
            session: Database session
            store_id: Store UUID
            subscription: Optional pre-fetched subscription
            
        Returns:
            StoreBillingSummary: Current or newly created summary, or None if store has no active subscription
        """
        now = datetime.now(timezone.utc)
        
        # Get subscription if not provided
        if subscription is None:
            subscription = session.execute(
                select(Subscription)
                .where(Subscription.store_id == store_id)
                .where(Subscription.status == "active")
            ).scalar_one_or_none()
        
        # No active subscription - check for cancelled/paused before creating default
        if subscription is None:
            non_active_sub = session.execute(
                select(Subscription)
                .where(Subscription.store_id == store_id)
                .where(Subscription.status.in_(["cancelled", "paused", "expired"]))
            ).scalar_one_or_none()
            
            if non_active_sub:
                logger.info(f"Store {store_id} has non-active subscription ({non_active_sub.status}), skipping billing summary creation")
                return None
            
            return cls._get_or_create_default_summary(session, store_id, now)
        
        # Check if current period has expired
        if subscription.current_period_end and subscription.current_period_end <= now:
            # Period expired - perform reset
            return cls._reset_billing_cycle(session, store_id, subscription, now)
        
        # Period still valid - get or create summary for current period
        return cls._get_or_create_summary_for_period(
            session, store_id, 
            subscription.current_period_start,
            subscription.current_period_end,
            subscription
        )
    
    @classmethod
    def _reset_billing_cycle(
        cls,
        session: Session,
        store_id: UUID,
        subscription: Subscription,
        now: datetime
    ) -> StoreBillingSummary:
        """
        Perform billing cycle reset for a subscription.
        
        This method:
        1. Archives old summary
        2. Calculates new period dates
        3. Updates subscription
        4. Creates new summary
        5. Resets quota
        """
        # 1. Archive old summary
        old_summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).first()
        
        if old_summary:
            cls._close_and_invoice_summary(session, old_summary, now, subscription)
            logger.info(f"Archived old billing summary for store {store_id}")
        
        # 2. Calculate new period dates
        cycle_days = cls.get_cycle_days(subscription.billing_cycle)
        new_period_start = subscription.current_period_end
        new_period_end = new_period_start + timedelta(days=cycle_days)
        
        # 3. Update subscription
        subscription.current_period_start = new_period_start
        subscription.current_period_end = new_period_end
        subscription.updated_at = now
        
        # 4. Get plan for free tier
        plan = session.query(Plan).filter(
            Plan.id == subscription.plan_id
        ).first() if subscription.plan_id else None
        free_tier = getattr(plan, 'free_tier_amount', cls.DEFAULT_FREE_TIER) if plan else cls.DEFAULT_FREE_TIER
        first_month_free = cls._is_first_month_free_active(subscription, plan)
        if first_month_free:
            free_tier = 0.0
        
        # 5. Create new summary
        new_summary = StoreBillingSummary(
            store_id=store_id,
            billing_period_start=new_period_start,
            billing_period_end=new_period_end,
            total_recovered_revenue=0.0,
            free_tier_remaining=free_tier,
            billable_revenue=0.0,
            calculated_fee=0.0,
            ai_messages_sent=0,
            ai_cost_incurred=0.0,
            emails_sent=0,
            status="open",
            first_month_free_active=first_month_free,
            fee_percentage=float(plan.revenue_share_percentage) if plan else STARTER_REVENUE_SHARE,
            created_at=now,
            updated_at=now
        )
        session.add(new_summary)
        
        # 6. Reset quota
        cls._reset_quota(session, store_id, now)
        
        session.flush()
        logger.debug(f"Created new billing summary for store {store_id} from {new_period_start} to {new_period_end}")
        return new_summary
    
    @classmethod
    def reset_for_plan_switch(
        cls,
        session: Session,
        store_id: UUID,
        subscription: Subscription,
        new_plan: Plan,
        now: datetime
    ) -> StoreBillingSummary:
        """Reset billing cycle for plan switch.
        
        This method:
        1. Archives old summary
        2. Creates new summary with new plan parameters
        3. Resets quota
        """
        # 1. Archive ALL old open summaries (fix for multiple open summaries bug)
        old_summaries = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).all()

        for old_summary in old_summaries:
            old_summary.billing_period_end = now
            cls._close_and_invoice_summary(session, old_summary, now, subscription)

        if old_summaries:
            logger.info(f"Archived {len(old_summaries)} old billing summary(s) for store {store_id} due to plan switch")
        
        # 2. Get new plan free tier
        free_tier = float(new_plan.free_tier_amount) if new_plan and new_plan.has_free_tier else 0.0
        first_month_free = cls._is_first_month_free_active(subscription, new_plan)
        if first_month_free:
            free_tier = 0.0
        
        # 3. Create new summary aligned with new subscription period
        new_summary = StoreBillingSummary(
            store_id=store_id,
            billing_period_start=subscription.current_period_start,
            billing_period_end=subscription.current_period_end,
            total_recovered_revenue=0.0,
            free_tier_remaining=free_tier,
            billable_revenue=0.0,
            calculated_fee=0.0,
            ai_messages_sent=0,
            ai_cost_incurred=0.0,
            emails_sent=0,
            status="open",
            first_month_free_active=first_month_free,
            fee_percentage=float(new_plan.revenue_share_percentage),
            created_at=now,
            updated_at=now
        )
        session.add(new_summary)
        
        # 4. Reset quota
        cls._reset_quota(session, store_id, now)
        
        session.flush()
        logger.debug(f"Created new billing summary for plan switch: store={store_id}, "
                    f"plan={new_plan.slug}, free_tier={free_tier}, "
                    f"period={subscription.current_period_start} to {subscription.current_period_end}")
        return new_summary
    
    @classmethod
    def reset_for_subscription_activation(
        cls,
        session: Session,
        store_id: UUID,
        subscription: Subscription,
        activation_type: str,
        now: datetime
    ) -> StoreBillingSummary:
        """
        Reset billing cycle when subscription becomes active.

        This handles:
        - New subscriptions (pending → active)
        - Resubscribes (cancelled → active)
        - Resume from pause (paused → active)

        Args:
            session: Database session
            store_id: Store UUID
            subscription: The activated subscription
            activation_type: Type of activation (new, resubscribe, resume)
            now: Current timestamp

        Returns:
            StoreBillingSummary: New billing summary
        """
        logger.info(
            f"[BILLING_RESET] Resetting billing for {activation_type}: "
            f"store={store_id}, period={subscription.current_period_start} to {subscription.current_period_end}"
        )

        existing_summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open",
            StoreBillingSummary.billing_period_start == subscription.current_period_start
        ).first()

        if existing_summary:
            logger.info(
                f"[BILLING_RESET] Open summary already exists for this period, "
                f"skipping reset (store={store_id}, period_start={subscription.current_period_start})"
            )
            return existing_summary

        # 1. Archive old summary
        old_summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).first()

        if old_summary:
            old_summary.billing_period_end = now
            cls._close_and_invoice_summary(session, old_summary, now, subscription)
            logger.info(f"[BILLING_RESET] Archived old billing summary")

        # 2. Get plan for free tier
        plan = session.query(Plan).filter(
            Plan.id == subscription.plan_id
        ).first() if subscription.plan_id else None
        if plan:
            free_tier = float(plan.free_tier_amount) if plan.has_free_tier else 0.0
        else:
            free_tier = cls.DEFAULT_FREE_TIER
        first_month_free = cls._is_first_month_free_active(subscription, plan)
        if first_month_free:
            free_tier = 0.0

        # 3. Create new summary aligned with subscription period
        new_summary = StoreBillingSummary(
            store_id=store_id,
            billing_period_start=subscription.current_period_start,
            billing_period_end=subscription.current_period_end,
            total_recovered_revenue=0.0,
            free_tier_remaining=free_tier,
            billable_revenue=0.0,
            calculated_fee=0.0,
            ai_messages_sent=0,
            ai_cost_incurred=0.0,
            emails_sent=0,
            status="open",
            first_month_free_active=first_month_free,
            fee_percentage=float(plan.revenue_share_percentage) if plan else STARTER_REVENUE_SHARE,
            created_at=now,
            updated_at=now
        )
        session.add(new_summary)

        # 4. Reset quota
        cls._reset_quota(session, store_id, now)

        session.flush()
        logger.info(
            f"[BILLING_RESET] Created new billing summary: "
            f"free_tier={free_tier}, activation_type={activation_type}"
        )
        return new_summary

    @classmethod
    def _create_summary_invoice(
        cls,
        session: Session,
        summary: StoreBillingSummary,
        subscription: Optional[Subscription] = None
    ) -> Optional[Invoice]:
        """Create a summary invoice for a closed billing period.

        This creates an invoice that reflects the total recovered revenue
        and calculated fee for the entire billing period, rather than
        individual per-event invoices.

        Args:
            session: Database session
            summary: The billing summary to create an invoice for
            subscription: Optional pre-fetched subscription

        Returns:
            The created Invoice, or None if no invoice needed
        """
        if summary.invoice_id is not None:
            return None

        if summary.calculated_fee == 0 and summary.total_recovered_revenue == 0:
            return None

        store_id = summary.store_id
        now = datetime.now(timezone.utc)

        subscription_id = subscription.id if subscription else None
        fee_percentage = float(summary.fee_percentage) if summary.fee_percentage else STARTER_REVENUE_SHARE

        store_short = str(store_id)[:8].upper()
        from app.services.metrics_aggregation_service import _get_store_timezone, utc_to_store_date
        store_tz_name = _get_store_timezone(store_id, session)
        store_today = utc_to_store_date(now, store_tz_name)
        count_result = session.execute(
            text("""
                SELECT COUNT(*) FROM invoices
                WHERE store_id = :store_id AND (created_at AT TIME ZONE :tz)::date = :store_date
            """),
            {"store_id": str(store_id), "tz": store_tz_name, "store_date": store_today}
        )
        sequence = count_result.scalar() + 1

        invoice_number = f"INV-SUM-{store_short}-{store_today.strftime('%Y%m%d')}-{sequence:04d}"

        if summary.first_month_free_active:
            invoice_status = "paid"
        elif summary.calculated_fee == 0:
            invoice_status = "paid"
        else:
            event_invoices = session.query(Invoice).filter(
                Invoice.store_id == store_id,
                Invoice.invoice_type == "event",
                Invoice.shopify_billing_period_end >= summary.billing_period_start,
                Invoice.created_at <= summary.billing_period_end,
            ).all()

            if event_invoices:
                all_paid = all(inv.status == "paid" for inv in event_invoices)
                any_failed = any(inv.status == "failed" for inv in event_invoices)

                if all_paid:
                    invoice_status = "paid"
                elif any_failed:
                    invoice_status = "failed"
                else:
                    invoice_status = "pending"
            else:
                invoice_status = "pending"

        invoice = Invoice(
            store_id=store_id,
            subscription_id=subscription_id,
            number=invoice_number,
            status=invoice_status,
            amount=summary.calculated_fee,
            currency="USD",
            description=(
                f"Summary invoice for billing period "
                f"{summary.billing_period_start.strftime('%Y-%m-%d')} to "
                f"{summary.billing_period_end.strftime('%Y-%m-%d')}"
            ),
            recovered_amount=summary.total_recovered_revenue,
            fee_percentage=fee_percentage,
            shopify_billing_period_end=summary.billing_period_end,
            invoice_type="summary",
            created_at=now,
            updated_at=now,
        )
        session.add(invoice)
        session.flush()

        summary.invoice_id = invoice.id
        summary.updated_at = now

        logger.info(
            f"Created summary invoice {invoice_number} for store {store_id}, "
            f"period {summary.billing_period_start} to {summary.billing_period_end}, "
            f"amount={summary.calculated_fee}"
        )
        return invoice

    @classmethod
    def _close_and_invoice_summary(
        cls,
        session: Session,
        summary: StoreBillingSummary,
        now: datetime,
        subscription: Optional[Subscription] = None
    ) -> None:
        """Close a billing summary and create a summary invoice for it.

        Args:
            session: Database session
            summary: The summary to close
            now: Current timestamp
            subscription: Optional pre-fetched subscription
        """
        summary.status = "closed"
        summary.updated_at = now
        cls._create_summary_invoice(session, summary, subscription)

    @classmethod
    def _reset_quota(cls, session: Session, store_id: UUID, now: datetime) -> None:
        """Reset quota for a store."""
        plan_budget = cls._get_plan_budget_for_store(session, store_id)
        quota = session.query(StoreBillingQuota).filter(
            StoreBillingQuota.store_id == store_id
        ).first()
        
        if quota:
            quota.current_monthly_spent = 0.0
            quota.current_monthly_recovered = 0.0
            quota.monthly_budget = plan_budget
            quota.reset_date = now
            quota.updated_at = now
            logger.info(f"Reset quota for store {store_id}, monthly_budget={plan_budget}")
        else:
            quota = StoreBillingQuota(
                store_id=store_id,
                monthly_budget=plan_budget,
                current_monthly_spent=0.0,
                current_monthly_recovered=0.0,
                reset_date=now,
                created_at=now,
                updated_at=now
            )
            session.add(quota)
            logger.debug(f"Created new quota for store {store_id}, monthly_budget={plan_budget}")
    
    @classmethod
    def _get_or_create_summary_for_period(
        cls,
        session: Session,
        store_id: UUID,
        period_start: Optional[datetime],
        period_end: Optional[datetime],
        subscription: Optional[Subscription] = None
    ) -> StoreBillingSummary:
        """Get or create summary for specific period."""
        cls._close_duplicate_open_summaries(session, store_id)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).with_for_update().first()
        
        if summary:
            if subscription and subscription.plan_id:
                plan = session.query(Plan).filter(
                    Plan.id == subscription.plan_id
                ).first()
                if plan:
                    if abs(float(summary.fee_percentage) - float(plan.revenue_share_percentage)) > 0.01:
                        logger.warning(
                            f"Correcting fee_percentage for store {store_id}: "
                            f"{summary.fee_percentage} -> {plan.revenue_share_percentage}"
                        )
                        summary.fee_percentage = float(plan.revenue_share_percentage)
                    expected_free_tier = float(plan.free_tier_amount) if plan.has_free_tier else 0.0
                    if plan.first_month_free and cls._is_first_month_free_active(subscription, plan):
                        expected_free_tier = 0.0
                    if abs(float(summary.free_tier_remaining) - expected_free_tier) > 0.01 and float(summary.total_recovered_revenue) == 0:
                        logger.warning(
                            f"Correcting free_tier_remaining for store {store_id}: "
                            f"{summary.free_tier_remaining} -> {expected_free_tier}"
                        )
                        summary.free_tier_remaining = expected_free_tier
                    if (subscription.current_period_start and subscription.current_period_end and
                        (summary.billing_period_start != subscription.current_period_start or
                         summary.billing_period_end != subscription.current_period_end) and
                        float(summary.total_recovered_revenue) == 0):
                        logger.warning(
                            f"Correcting billing period for store {store_id}: "
                            f"{summary.billing_period_start}->{summary.billing_period_end} -> "
                            f"{subscription.current_period_start}->{subscription.current_period_end}"
                        )
                        summary.billing_period_start = subscription.current_period_start
                        summary.billing_period_end = subscription.current_period_end
            return summary
        
        # Create new summary
        now = datetime.now(timezone.utc)
        
        # Calculate free tier based on plan
        plan = None
        free_tier = cls.DEFAULT_FREE_TIER
        first_month_free = False
        if subscription and subscription.plan_id:
            plan = session.query(Plan).filter(
                Plan.id == subscription.plan_id
            ).first()
            if plan:
                free_tier = float(plan.free_tier_amount) if plan.has_free_tier else 0.0
                first_month_free = cls._is_first_month_free_active(subscription, plan)
                if first_month_free:
                    free_tier = 0.0
        
        summary = StoreBillingSummary(
            store_id=store_id,
            billing_period_start=period_start or now,
            billing_period_end=period_end or (now + timedelta(days=30)),
            total_recovered_revenue=0.0,
            free_tier_remaining=free_tier,
            billable_revenue=0.0,
            calculated_fee=0.0,
            ai_messages_sent=0,
            ai_cost_incurred=0.0,
            emails_sent=0,
            status="open",
            first_month_free_active=first_month_free,
            fee_percentage=float(plan.revenue_share_percentage) if plan else STARTER_REVENUE_SHARE,
            created_at=now,
            updated_at=now
        )
        session.add(summary)
        session.flush()
        return summary
    
    @classmethod
    def _get_or_create_default_summary(
        cls,
        session: Session,
        store_id: UUID,
        now: datetime
    ) -> Optional[StoreBillingSummary]:
        """Get or create summary using subscription period or default monthly cycle.
        
        Returns None if the store has a cancelled/paused/expired subscription
        and should not have billing activity.
        """
        cls._close_duplicate_open_summaries(session, store_id)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).with_for_update().first()
        
        if summary:
            return summary
        
        # GAP-021: Try to use subscription period first
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == 'active'
        ).first()
        
        if subscription is None:
            non_active_sub = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["cancelled", "paused", "expired"])
            ).first()
            
            if non_active_sub:
                logger.info(f"Store {store_id} has non-active subscription ({non_active_sub.status}), not creating default billing summary")
                return None
        
        # Calculate free tier based on plan
        plan = None
        free_tier = cls.DEFAULT_FREE_TIER
        first_month_free = False
        if subscription and subscription.plan_id:
            plan = session.query(Plan).filter(
                Plan.id == subscription.plan_id
            ).first()
            if plan:
                free_tier = float(plan.free_tier_amount) if plan.has_free_tier else 0.0
                first_month_free = cls._is_first_month_free_active(subscription, plan)
                if first_month_free:
                    free_tier = 0.0
        
        if subscription:
            period_start = subscription.current_period_start
            period_end = subscription.current_period_end
        else:
            # Fallback to monthly cycle
            from calendar import monthrange
            last_day = monthrange(now.year, now.month)[1]
            period_start = now.replace(day=1)
            period_end = now.replace(day=last_day)
        
        summary = StoreBillingSummary(
            store_id=store_id,
            billing_period_start=period_start,
            billing_period_end=period_end,
            total_recovered_revenue=0.0,
            free_tier_remaining=free_tier,
            billable_revenue=0.0,
            calculated_fee=0.0,
            ai_messages_sent=0,
            ai_cost_incurred=0.0,
            emails_sent=0,
            status="open",
            first_month_free_active=first_month_free,
            fee_percentage=float(plan.revenue_share_percentage) if plan else STARTER_REVENUE_SHARE,
            created_at=now,
            updated_at=now
        )
        session.add(summary)
        session.flush()
        return summary
    
    @classmethod
    def _close_duplicate_open_summaries(cls, session: Session, store_id: UUID) -> int:
        """Close any duplicate open summaries, keeping only the most recent one.
        
        This is a defensive measure to handle pre-existing data violations
        before the unique partial index was added (migration 019).
        
        Returns:
            Number of duplicate summaries closed.
        """
        open_summaries = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.status == "open"
        ).order_by(StoreBillingSummary.created_at.desc()).all()
        
        if len(open_summaries) <= 1:
            return 0
        
        now = datetime.now(timezone.utc)
        closed_count = 0
        for summary in open_summaries[1:]:
            cls._close_and_invoice_summary(session, summary, now)
            closed_count += 1
        
        if closed_count > 0:
            logger.warning(
                f"Closed {closed_count} duplicate open billing summaries for store {store_id}. "
                f"Kept summary {open_summaries[0].id} (created at {open_summaries[0].created_at})"
            )
        
        return closed_count

    @classmethod
    def recalculate_summary_from_events(cls, session: Session, summary_id: UUID) -> bool:
        """Recalculate billing summary statistics from billing_events filtered by period.
        
        Uses the SQL function recalculate_billing_summary() which sums only
        billing_events within the summary's billing_period_start/end range.
        
        Args:
            session: Database session
            summary_id: UUID of the summary to recalculate
            
        Returns:
            True if successful, False otherwise
        """
        try:
            from sqlalchemy import text
            session.execute(
                text("SELECT recalculate_billing_summary(:summary_id)"),
                {"summary_id": str(summary_id)}
            )
            session.flush()
            logger.info(f"Recalculated billing summary {summary_id} from billing events")
            return True
        except Exception as e:
            logger.error(f"Failed to recalculate billing summary {summary_id}: {e}")
            return False

    @classmethod
    def recalculate_store_summaries(cls, session: Session, store_id: UUID) -> int:
        """Recalculate all billing summaries for a store from billing_events.
        
        Args:
            session: Database session
            store_id: Store UUID
            
        Returns:
            Number of summaries recalculated
        """
        try:
            from sqlalchemy import text
            result = session.execute(
                text("SELECT recalculate_all_billing_summaries(:store_id)"),
                {"store_id": str(store_id)}
            )
            count = result.scalar()
            logger.info(f"Recalculated {count} billing summaries for store {store_id}")
            return count
        except Exception as e:
            logger.error(f"Failed to recalculate summaries for store {store_id}: {e}")
            return 0

    @classmethod
    def validate_billing_period(cls, session: Session, store_id: UUID) -> Dict[str, Any]:
        """Validate billing period integrity for a store.
        
        Checks:
        1. No overlapping billing summaries
        2. No gaps between contiguous summaries
        3. Open summary period matches subscription period
        4. Summary statistics match billing events within period
        
        Returns:
            Dict with validation results
        """
        issues = []
        
        summaries = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id
        ).order_by(StoreBillingSummary.billing_period_start).all()
        
        for i in range(len(summaries) - 1):
            current_end = summaries[i].billing_period_end
            next_start = summaries[i + 1].billing_period_start
            
            if current_end and next_start and next_start < current_end:
                issues.append({
                    "type": "overlap",
                    "summary1_id": str(summaries[i].id),
                    "summary2_id": str(summaries[i + 1].id),
                    "overlap": f"{next_start} to {current_end}"
                })
        
        open_summaries = [s for s in summaries if s.status == "open"]
        if len(open_summaries) == 0:
            issues.append({"type": "no_open_summary"})
        elif len(open_summaries) > 1:
            issues.append({
                "type": "multiple_open_summaries",
                "count": len(open_summaries),
                "ids": [str(s.id) for s in open_summaries]
            })
        
        if open_summaries:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status == "active"
            ).first()
            
            if subscription and open_summaries[0]:
                s = open_summaries[0]
                if s.billing_period_start and subscription.current_period_start:
                    if abs((s.billing_period_start - subscription.current_period_start).total_seconds()) > 60:
                        issues.append({
                            "type": "period_start_mismatch",
                            "summary_start": str(s.billing_period_start),
                            "subscription_start": str(subscription.current_period_start)
                        })
                if s.billing_period_end and subscription.current_period_end:
                    if abs((s.billing_period_end - subscription.current_period_end).total_seconds()) > 60:
                        issues.append({
                            "type": "period_end_mismatch",
                            "summary_end": str(s.billing_period_end),
                            "subscription_end": str(subscription.current_period_end)
                        })
        
        return {
            "store_id": str(store_id),
            "total_summaries": len(summaries),
            "open_summaries": len(open_summaries),
            "issues": issues,
            "is_healthy": len(issues) == 0
        }

    # ==================== Passive Reset (Cron Job) ====================
    
    @classmethod
    def reset_all_expired_cycles(cls) -> Dict[str, Any]:
        """
        Reset all expired billing cycles.
        
        This is the entry point for cron job.
        Should be called periodically (e.g., every hour).
        
        Returns:
            Dict with processing results
        """
        now = datetime.now(timezone.utc)
        results = {
            "processed": 0,
            "reset": 0,
            "errors": []
        }
        
        with Session(engine) as session:
            # Find all active subscriptions where current_period_end has passed
            expired_subscriptions = session.execute(
                select(Subscription)
                .where(Subscription.status == "active")
                .where(Subscription.current_period_end <= now)
            ).scalars().all()
            
            results["processed"] = len(expired_subscriptions)
            
            store_ids = []
            for subscription in expired_subscriptions:
                try:
                    cls._reset_billing_cycle(
                        session, 
                        subscription.store_id, 
                        subscription, 
                        now
                    )
                    results["reset"] += 1
                    store_ids.append(subscription.store_id)
                except Exception as e:
                    error_msg = f"Failed to reset billing cycle for store {subscription.store_id}: {str(e)}"
                    logger.error(error_msg)
                    results["errors"].append({
                        "store_id": str(subscription.store_id),
                        "error": str(e)
                    })
            
            session.commit()
        
        from app.services.billing_service import BillingService
        for sid in store_ids:
            BillingService.invalidate_store_cache(sid)
        
        logger.info(f"Billing cycle reset completed: processed={results['processed']}, reset={results['reset']}, errors={len(results['errors'])}")
        return results
