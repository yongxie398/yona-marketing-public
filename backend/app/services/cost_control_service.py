"""Service for managing AI cost controls and budget enforcement"""
import logging
import time
from typing import Dict, Any, Optional, Tuple
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from app.db import engine
from app.models import StoreBillingQuota, Message
from app.models.billing import BillingEvent, StoreBillingSummary, Plan, Subscription
from app.models.store_metrics_daily_sqlalchemy import StoreMetricsDailySQL
from app.services.platform_safety_service import PlatformSafetyService
from app.services.billing_cycle_manager import BillingCycleManager

logger = logging.getLogger(__name__)

_feature_cache: Dict[str, Tuple[Dict[str, Any], float]] = {}
_FEATURE_CACHE_TTL = 60


def invalidate_feature_cache(store_id: UUID = None):
    if store_id is None:
        _feature_cache.clear()
        logger.debug(f"Cleared entire feature cache")
    else:
        store_id_str = str(store_id)
        keys_to_remove = [k for k in _feature_cache if k.startswith(f"{store_id_str}:")]
        for k in keys_to_remove:
            _feature_cache.pop(k, None)
        logger.debug(f"Invalidated feature cache for store {store_id} ({len(keys_to_remove)} entries)")


class CostControlService:
    """Service for managing AI cost controls and budget enforcement.
    
    This service provides centralized cost tracking and budget management for AI operations.
    
    Key Methods:
    - check_ai_message_cap(): Use for AI gating - checks if store can send AI messages
    - record_ai_message(): Use after AI generation - tracks AI costs across all tables
    - record_message_delivered(): Use after email delivery - tracks email delivery metrics
    - enforce_ai_budget(): Use for billing/dashboard only - not for gating decisions
    
    Tracking Flow:
    1. AI Generation: Call record_ai_message() immediately after AI content generation
       Updates: store_billing_summaries (ai_messages_sent, ai_cost_incurred)
                store_billing_quotas (current_monthly_spent)
                store_metrics_daily (ai_messages_sent, ai_cost_incurred)
    
    2. Email Delivery: Call record_message_delivered() after email is sent
       Updates: store_billing_summaries (emails_sent)
                store_metrics_daily (emails_sent)
    """
    
    DEFAULT_AI_MESSAGE_COST = 0.02
    DEFAULT_AI_MESSAGE_LIMIT = 20
    DEFAULT_MONTHLY_BUDGET = 7.50
    MAX_AI_BUDGET = 100.00  # Maximum allowed budget
    LOW_PERFORMER_THRESHOLD = 50
    HIGH_PERFORMER_THRESHOLD = 200
    LOW_PERFORMER_AI_LIMIT = 10
    HIGH_PERFORMER_AI_MULTIPLIER = 2.5
    
    @staticmethod
    async def initialize_store_billing_quota(
        store_id: UUID, 
        monthly_budget: float = None
    ) -> Dict[str, Any]:
        """Initialize billing quota for a new store.
        
        This should be called when a store is created or subscription is activated.
        
        Args:
            store_id: The store UUID
            monthly_budget: Monthly AI budget (defaults to DEFAULT_MONTHLY_BUDGET)
            
        Returns:
            Dict with success status and quota info
        """
        if monthly_budget is None:
            from app.services.billing_cycle_manager import BillingCycleManager
            with Session(engine) as plan_session:
                monthly_budget = BillingCycleManager._get_plan_budget_for_store(plan_session, store_id)
        
        # Validate budget is within allowed range
        if monthly_budget <= 0 or monthly_budget > CostControlService.MAX_AI_BUDGET:
            return {
                "success": False,
                "error": f"Budget must be between 0 and {CostControlService.MAX_AI_BUDGET}"
            }
        
        try:
            with Session(engine) as session:
                # Check if quota already exists
                existing = session.query(StoreBillingQuota).filter(
                    StoreBillingQuota.store_id == store_id
                ).first()
                
                if existing:
                    return {
                        "success": True,
                        "quota_id": str(existing.id),
                        "message": "Quota already exists",
                        "created": False
                    }
                
                # Create new quota
                quota = StoreBillingQuota(
                    store_id=store_id,
                    monthly_budget=monthly_budget,
                    current_monthly_spent=0.0,
                    current_monthly_recovered=0.0,
                    reset_date=datetime.utcnow()
                )
                session.add(quota)
                session.commit()
                session.refresh(quota)
                
                return {
                    "success": True,
                    "quota_id": str(quota.id),
                    "monthly_budget": float(quota.monthly_budget),
                    "message": "Quota created successfully",
                    "created": True
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    @staticmethod
    async def initialize_store_billing_summary(store_id: UUID) -> Dict[str, Any]:
        """Initialize billing summary for a new store.
        
        This should be called when a store is created or subscription is activated.
        Uses BillingCycleManager to ensure proper billing period based on subscription.
        
        Args:
            store_id: The store UUID
            
        Returns:
            Dict with success status and summary info
        """
        try:
            with Session(engine) as session:
                summary = BillingCycleManager.ensure_fresh_billing_period(session, store_id)
                if summary is None:
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                session.commit()
                
                if summary.created_at and summary.created_at > datetime.now(timezone.utc) - timedelta(seconds=5):
                    # Summary was just created
                    return {
                        "success": True,
                        "summary_id": str(summary.id),
                        "free_tier_remaining": float(summary.free_tier_remaining),
                        "billing_period_start": summary.billing_period_start.isoformat() if summary.billing_period_start else None,
                        "billing_period_end": summary.billing_period_end.isoformat() if summary.billing_period_end else None,
                        "message": "Summary created successfully",
                        "created": True
                    }
                else:
                    # Summary already existed
                    return {
                        "success": True,
                        "summary_id": str(summary.id),
                        "free_tier_remaining": float(summary.free_tier_remaining),
                        "billing_period_start": summary.billing_period_start.isoformat() if summary.billing_period_start else None,
                        "billing_period_end": summary.billing_period_end.isoformat() if summary.billing_period_end else None,
                        "message": "Summary already exists for current period",
                        "created": False
                    }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    @staticmethod
    async def enforce_ai_budget(store_id: UUID) -> Dict[str, Any]:
        """Check if store is within budget and return cost control settings.
        
        **NOTE**: This method is for billing/dashboard purposes only.
        For AI gating decisions, use check_ai_message_cap() instead.
        
        This method checks budget utilization but does not check message count limits.
        It returns cost control settings for adjusting AI behavior based on budget.
        
        For gating AI generation (can/cannot send AI messages), use:
            check_ai_message_cap() - checks message count limits
        
        For budget tracking and dashboard display, use:
            enforce_ai_budget() - this method
        """
        platform_check = await PlatformSafetyService.can_use_ai(store_id)
        
        if not platform_check["can_use_ai"]:
            return {
                "within_budget": False,
                "use_ai_heavily": False,
                "template_priority": 1.0,
                "frequency_cap_multiplier": 0.0,
                "downgrade_to_cached": True,
                "reason": platform_check.get("reason", "platform_disabled"),
                "message": platform_check.get("message", "AI disabled")
            }
        
        with Session(engine) as session:
            quota = session.query(StoreBillingQuota).filter(
                StoreBillingQuota.store_id == store_id
            ).first()
            
            if not quota:
                return {
                    "within_budget": True,
                    "use_ai_heavily": True,
                    "template_priority": 0.1,
                    "frequency_cap_multiplier": 1.0
                }
            
            budget_utilization = float(quota.current_monthly_spent) / float(quota.monthly_budget) if quota.monthly_budget > 0 else 0
            
            if budget_utilization > 0.8:
                return {
                    "within_budget": False,
                    "use_ai_heavily": False,
                    "template_priority": 0.8,
                    "frequency_cap_multiplier": 0.5,
                    "downgrade_to_cached": True,
                    "budget_utilization": budget_utilization
                }
            elif budget_utilization > 0.6:
                return {
                    "within_budget": True,
                    "use_ai_heavily": False,
                    "template_priority": 0.6,
                    "frequency_cap_multiplier": 0.8,
                    "budget_utilization": budget_utilization
                }
            else:
                return {
                    "within_budget": True,
                    "use_ai_heavily": True,
                    "template_priority": 0.2,
                    "frequency_cap_multiplier": 1.0,
                    "budget_utilization": budget_utilization
                }

    @staticmethod
    async def should_process_event(store_id: UUID, event_data: Dict) -> bool:
        """Apply event filtering to reduce unnecessary AI processing"""
        if event_data.get('cart_value', 0) < 20:
            return False
            
        if event_data.get('product_view_count', 0) < 2:
            return False
            
        customer_id = event_data.get('customer_id')
        if customer_id:
            recent_emails = await CostControlService.get_recent_emails_count(
                store_id, customer_id, hours=24
            )
            if recent_emails >= 1:
                return False
        
        cost_settings = await CostControlService.enforce_ai_budget(store_id)
        if not cost_settings['within_budget']:
            if event_data.get('cart_value', 0) < 50:
                return False
        
        return True

    @staticmethod
    async def get_recent_emails_count(store_id: UUID, customer_id: UUID, hours: int = 24) -> int:
        """Get count of emails sent to customer in the last N hours"""
        with Session(engine) as session:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            count = session.query(func.count(Message.id)).filter(
                Message.store_id == store_id,
                Message.customer_id == customer_id,
                Message.sent_at >= cutoff_time,
                Message.status == "sent"
            ).scalar() or 0
            
            return int(count)

    @staticmethod
    async def get_ai_message_limit(store_id: UUID) -> Dict[str, Any]:
        """
        Get AI message limit for a store based on plan (V1: Hard limits).
        
        V1 Pricing Model:
        - Starter: 500 AI messages/month (hard limit)
        - Growth: Unlimited (None)
        """
        with Session(engine) as session:
            summary = await CostControlService._get_or_create_summary(session, store_id)
            if summary is None:
                return {
                    "plan": "none",
                    "limit": 0,
                    "effective_limit": 0,
                    "unlimited": False,
                    "messages_sent": 0,
                    "remaining": 0,
                    "usage_percent": 0,
                    "can_send_ai": False,
                    "show_warning": True,
                    "limit_reached": True,
                    "revenue_tier": "none",
                    "recovered_revenue": 0,
                }
            plan = await CostControlService._get_store_plan(session, store_id)
            
            plan_limit = plan.ai_messages_limit if plan else CostControlService.DEFAULT_AI_MESSAGE_LIMIT
            recovered = float(summary.total_recovered_revenue or 0)
            
            if recovered < 50:
                revenue_tier = "low"
            elif recovered < 200:
                revenue_tier = "medium"
            else:
                revenue_tier = "high"
            
            if plan_limit is None:
                return {
                    "plan": plan.slug if plan else "starter",
                    "limit": None,
                    "effective_limit": None,
                    "unlimited": True,
                    "messages_sent": summary.ai_messages_sent,
                    "remaining": None,
                    "usage_percent": 0,
                    "can_send_ai": True,
                    "show_warning": False,
                    "limit_reached": False,
                    "revenue_tier": revenue_tier,
                    "recovered_revenue": recovered,
                }
            
            remaining = max(0, plan_limit - summary.ai_messages_sent)
            usage_percent = (summary.ai_messages_sent / plan_limit) * 100 if plan_limit > 0 else 0
            
            return {
                "plan": plan.slug if plan else "starter",
                "limit": plan_limit,
                "effective_limit": plan_limit,
                "unlimited": False,
                "messages_sent": summary.ai_messages_sent,
                "remaining": remaining,
                "usage_percent": usage_percent,
                "can_send_ai": remaining > 0,
                "show_warning": usage_percent >= 80,
                "limit_reached": remaining <= 0,
                "revenue_tier": revenue_tier,
                "recovered_revenue": recovered,
            }

    @staticmethod
    async def check_ai_message_cap(store_id: UUID) -> Dict[str, Any]:
        """Check if store can send another AI-generated message."""
        limit_info = await CostControlService.get_ai_message_limit(store_id)
        
        # If limit reached and not unlimited, suggest using templates
        if not limit_info["can_send_ai"] and not limit_info.get("unlimited"):
            return {
                "can_send": False,
                "use_template": True,  # Fallback to static template
                "remaining": 0,
                "limit": limit_info["limit"],
                "sent": limit_info["messages_sent"],
                "message": "AI message limit reached. Using static templates. Upgrade to Growth for unlimited AI."
            }
        
        return {
            "can_send": limit_info["can_send_ai"],
            "use_template": False,
            "remaining": limit_info.get("remaining"),
            "limit": limit_info.get("limit"),
            "sent": limit_info["messages_sent"]
        }

    @staticmethod
    async def record_ai_message(store_id: UUID, cost: float = None) -> Dict[str, Any]:
        """Record an AI-generated message for cost control.
        
        This method updates all tracking tables atomically in a single transaction:
        - store_billing_summaries: ai_messages_sent, ai_cost_incurred (via atomic SQL UPDATE)
        - store_billing_quotas: current_monthly_spent
        - store_metrics_daily: ai_messages_sent, ai_cost_incurred
        """
        if cost is None or cost <= 0:
            cost = CostControlService.DEFAULT_AI_MESSAGE_COST
        
        with Session(engine) as ensure_session:
            try:
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    logger.info(f"Skipping AI message recording for store {store_id}: no active billing")
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                ensure_session.commit()
            except Exception as e:
                logger.warning(f"Failed to ensure fresh billing period for store {store_id}: {e}")
                ensure_session.rollback()

        with Session(engine) as session:
            try:
                session.execute(
                    text("""
                        UPDATE store_billing_summaries
                        SET ai_messages_sent = ai_messages_sent + 1,
                            ai_cost_incurred = ai_cost_incurred + :cost,
                            updated_at = NOW()
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id), "cost": cost}
                )
                
                session.execute(
                    text("""
                        UPDATE store_billing_quotas
                        SET current_monthly_spent = current_monthly_spent + :cost,
                            updated_at = NOW()
                        WHERE store_id = :store_id
                    """),
                    {"store_id": str(store_id), "cost": cost}
                )
                
                from app.services.metrics_aggregation_service import get_store_local_date
                today = get_store_local_date(store_id, session)
                
                session.execute(
                    text("""
                        INSERT INTO store_metrics_daily (
                            store_id, date, messages_sent, emails_sent,
                            ai_messages_sent, revenue_attributed, billable_revenue,
                            net_revenue, calculated_fee, ai_cost_incurred,
                            product_views, cart_adds
                        ) VALUES (
                            :store_id, :today, 0, 0, 1, 0.0, 0.0, 0.0, 0.0, :cost, 0, 0
                        )
                        ON CONFLICT (store_id, date) DO UPDATE SET
                            ai_messages_sent = store_metrics_daily.ai_messages_sent + 1,
                            ai_cost_incurred = store_metrics_daily.ai_cost_incurred + :cost
                    """),
                    {"store_id": str(store_id), "today": today, "cost": cost}
                )
                
                session.commit()
                
                summary_result = session.execute(
                    text("""
                        SELECT ai_messages_sent, ai_cost_incurred 
                        FROM store_billing_summaries 
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                ai_messages = summary_result[0] if summary_result else 0
                ai_cost = float(summary_result[1]) if summary_result else 0.0
                
                logger.info(f"AI message recorded for store {store_id}: messages={ai_messages}, cost={cost}")
                
            except Exception as e:
                session.rollback()
                logger.error(f"Failed to record AI message for store {store_id}: {e}")
                raise
            
            limit_info = await CostControlService.get_ai_message_limit(store_id)
            
            return {
                "success": True,
                "ai_messages_sent": ai_messages,
                "ai_cost_incurred": ai_cost,
                "remaining": limit_info.get("remaining"),
                "limit": limit_info.get("effective_limit", limit_info.get("limit"))
            }

    @staticmethod
    async def record_message_delivered(
        store_id: UUID,
        message_type: str = "email"
    ) -> Dict[str, Any]:
        """Record a message delivery across all tracking tables atomically.
        
        This unified method consolidates email delivery tracking by updating
        both store_billing_summaries and store_metrics_daily in a single transaction.
        
        Args:
            store_id: The store UUID
            message_type: Type of message ("email", "sms")
            
        Returns:
            Dict with success status and updated counts
        """
        try:
            with Session(engine) as ensure_session:
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    logger.info(f"Skipping message delivery recording for store {store_id}: no active billing")
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                ensure_session.commit()

            with Session(engine) as session:
                if message_type == "email":
                    session.execute(
                        text("""
                            UPDATE store_billing_summaries
                            SET emails_sent = emails_sent + 1,
                                updated_at = NOW()
                            WHERE store_id = :store_id AND status = 'open'
                        """),
                        {"store_id": str(store_id)}
                    )
                
                from app.services.metrics_aggregation_service import get_store_local_date
                today = get_store_local_date(store_id, session)
                
                if message_type == "email":
                    session.execute(
                        text("""
                            INSERT INTO store_metrics_daily (
                                store_id, date, messages_sent, emails_sent,
                                ai_messages_sent, revenue_attributed, billable_revenue,
                                net_revenue, calculated_fee, ai_cost_incurred,
                                product_views, cart_adds
                            ) VALUES (
                                :store_id, :today, 0, 1, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0
                            )
                            ON CONFLICT (store_id, date) DO UPDATE SET
                                emails_sent = store_metrics_daily.emails_sent + 1
                        """),
                        {"store_id": str(store_id), "today": today}
                    )
                
                session.commit()
                
                emails_result = session.execute(
                    text("""
                        SELECT emails_sent FROM store_billing_summaries
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                emails_sent = emails_result[0] if emails_result else 0
                
                logger.info(f"Message delivery recorded for store {store_id}: type={message_type}")
                
                return {
                    "success": True,
                    "emails_sent": emails_sent,
                    "message_type": message_type
                }
                
        except Exception as e:
            logger.error(f"Failed to record message delivery for store {store_id}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    @staticmethod
    async def record_email_sent(store_id: UUID) -> Dict[str, Any]:
        """Record an email sent for billing summary tracking.
        
        **DEPRECATED**: Use record_message_delivered() instead for unified tracking.
        This method only updates store_billing_summaries and does not update
        store_metrics_daily, leading to inconsistent metrics.
        
        Args:
            store_id: The store UUID
            
        Returns:
            Dict with success status and updated email count
        
        Deprecated:
            Use record_message_delivered() instead for complete tracking across
            both store_billing_summaries and store_metrics_daily tables.
        """
        try:
            with Session(engine) as ensure_session:
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    logger.info(f"Skipping email sent recording for store {store_id}: no active billing")
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                ensure_session.commit()

            with Session(engine) as session:
                session.execute(
                    text("""
                        UPDATE store_billing_summaries
                        SET emails_sent = emails_sent + 1,
                            updated_at = NOW()
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                )
                session.commit()
                
                emails_result = session.execute(
                    text("""
                        SELECT emails_sent FROM store_billing_summaries
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                emails_sent = emails_result[0] if emails_result else 0
                
                return {
                    "success": True,
                    "emails_sent": emails_sent
                }
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to record email sent: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    @staticmethod
    async def update_recovered_revenue(
        store_id: UUID, 
        revenue_amount: float,
        free_tier_used: float = 0.0,
        billable_revenue: float = 0.0,
        calculated_fee: float = 0.0
    ) -> Dict[str, Any]:
        """Update recovered revenue in both quota and summary tables.
        
        This ensures consistency between store_billing_quotas and store_billing_summaries.
        Should be called when revenue is attributed to a message.
        Uses atomic SQL UPDATEs to prevent lost updates under concurrent access.
        
        Args:
            store_id: The store UUID
            revenue_amount: Total amount of revenue to add
            free_tier_used: Amount of free tier used for this revenue
            billable_revenue: Amount of revenue that is billable (after free tier)
            calculated_fee: Fee calculated for this revenue
            
        Returns:
            Dict with success status and updated totals
        """
        try:
            with Session(engine) as ensure_session:
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    logger.info(f"Skipping recovered revenue update for store {store_id}: no active billing")
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                ensure_session.commit()

            with Session(engine) as session:
                session.execute(
                    text("""
                        UPDATE store_billing_summaries
                        SET total_recovered_revenue = total_recovered_revenue + :revenue,
                            free_tier_remaining = GREATEST(0, free_tier_remaining - :free_tier_used),
                            billable_revenue = billable_revenue + :billable,
                            calculated_fee = calculated_fee + :fee,
                            updated_at = NOW()
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {
                        "store_id": str(store_id),
                        "revenue": revenue_amount,
                        "free_tier_used": free_tier_used,
                        "billable": billable_revenue,
                        "fee": calculated_fee
                    }
                )
                
                session.execute(
                    text("""
                        UPDATE store_billing_quotas
                        SET current_monthly_recovered = COALESCE(current_monthly_recovered, 0) + :revenue,
                            updated_at = NOW()
                        WHERE store_id = :store_id
                    """),
                    {"store_id": str(store_id), "revenue": revenue_amount}
                )
                
                session.commit()
                
                result = session.execute(
                    text("""
                        SELECT total_recovered_revenue, free_tier_remaining,
                               billable_revenue, calculated_fee
                        FROM store_billing_summaries
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                quota_result = session.execute(
                    text("""
                        SELECT current_monthly_recovered
                        FROM store_billing_quotas
                        WHERE store_id = :store_id
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                return {
                    "success": True,
                    "quota_recovered": float(quota_result[0]) if quota_result else 0.0,
                    "summary_recovered": float(result[0]) if result else 0.0,
                    "free_tier_remaining": float(result[1]) if result else 0.0,
                    "billable_revenue": float(result[2]) if result else 0.0,
                    "calculated_fee": float(result[3]) if result else 0.0
                }
        except Exception as e:
            logger.error(f"Failed to update recovered revenue for store {store_id}: {e}", exc_info=True)
            raise

    @staticmethod
    def update_recovered_revenue_sync(
        store_id: UUID,
        revenue_amount: float,
        free_tier_used: float = 0.0,
        billable_revenue: float = 0.0,
        calculated_fee: float = 0.0
    ) -> Dict[str, Any]:
        """Synchronous version of update_recovered_revenue for use within synchronous contexts.

        This method is identical to update_recovered_revenue but does not use async/await,
        making it safe to call from synchronous code blocks.
        Uses atomic SQL UPDATEs to prevent lost updates under concurrent access.
        """
        try:
            with Session(engine) as ensure_session:
                result = BillingCycleManager.ensure_fresh_billing_period(ensure_session, store_id)
                if result is None:
                    logger.info(f"Skipping recovered revenue sync update for store {store_id}: no active billing")
                    return {
                        "success": False,
                        "error": "Store has no active billing. Subscription may be cancelled or paused."
                    }
                ensure_session.commit()

            with Session(engine) as session:
                session.execute(
                    text("""
                        UPDATE store_billing_summaries
                        SET total_recovered_revenue = total_recovered_revenue + :revenue,
                            free_tier_remaining = GREATEST(0, free_tier_remaining - :free_tier_used),
                            billable_revenue = billable_revenue + :billable,
                            calculated_fee = calculated_fee + :fee,
                            updated_at = NOW()
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {
                        "store_id": str(store_id),
                        "revenue": revenue_amount,
                        "free_tier_used": free_tier_used,
                        "billable": billable_revenue,
                        "fee": calculated_fee
                    }
                )

                session.execute(
                    text("""
                        UPDATE store_billing_quotas
                        SET current_monthly_recovered = COALESCE(current_monthly_recovered, 0) + :revenue,
                            updated_at = NOW()
                        WHERE store_id = :store_id
                    """),
                    {"store_id": str(store_id), "revenue": revenue_amount}
                )

                session.commit()

                result = session.execute(
                    text("""
                        SELECT total_recovered_revenue, free_tier_remaining,
                               billable_revenue, calculated_fee
                        FROM store_billing_summaries
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()

                quota_result = session.execute(
                    text("""
                        SELECT current_monthly_recovered
                        FROM store_billing_quotas
                        WHERE store_id = :store_id
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()

                return {
                    "success": True,
                    "quota_recovered": float(quota_result[0]) if quota_result else 0.0,
                    "summary_recovered": float(result[0]) if result else 0.0,
                    "free_tier_remaining": float(result[1]) if result else 0.0,
                    "billable_revenue": float(result[2]) if result else 0.0,
                    "calculated_fee": float(result[3]) if result else 0.0
                }
        except Exception as e:
            logger.error(f"Failed to update recovered revenue for store {store_id}: {e}", exc_info=True)
            raise

    @staticmethod
    async def set_free_tier(store_id: UUID, amount: float) -> Dict[str, Any]:
        """Set free tier to specific amount (for plan changes).
        
        Args:
            store_id: The store UUID
            amount: New free tier amount (0 for plans without free tier)
            
        Returns:
            Dict with success status and new free tier amount
        """
        try:
            with Session(engine) as session:
                old_result = session.execute(
                    text("""
                        SELECT free_tier_remaining FROM store_billing_summaries
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id)}
                ).fetchone()
                
                old_free_tier = float(old_result[0]) if old_result else 0.0
                
                session.execute(
                    text("""
                        UPDATE store_billing_summaries
                        SET free_tier_remaining = :amount,
                            updated_at = NOW()
                        WHERE store_id = :store_id AND status = 'open'
                    """),
                    {"store_id": str(store_id), "amount": amount}
                )
                
                session.commit()
                
                return {
                    "success": True,
                    "old_free_tier": old_free_tier,
                    "new_free_tier": amount,
                    "message": f"Free tier changed from {old_free_tier} to {amount}"
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    @staticmethod
    async def check_flow_concurrency(store_id: UUID, customer_id: UUID) -> Dict[str, Any]:
        """
        Check if customer can have another active flow.
        Max 2 active flows per customer (per PRD).
        
        Note: SequenceEnrollment feature has been deprecated. 
        This method now returns default values allowing flows.
        """
        # Sequence enrollment feature removed - default to allowing flows
        active_flows = 0
        max_flows = 2
        
        return {
            "can_start_flow": True,
            "active_flows": active_flows,
            "max_flows": max_flows,
            "remaining": max_flows,
            "note": "Sequence enrollment feature deprecated"
        }

    @staticmethod
    async def get_comprehensive_cost_control(store_id: UUID) -> Dict[str, Any]:
        """Get comprehensive cost control status for a store."""
        budget_status = await CostControlService.enforce_ai_budget(store_id)
        ai_limit = await CostControlService.get_ai_message_limit(store_id)
        
        with Session(engine) as session:
            quota = session.query(StoreBillingQuota).filter(
                StoreBillingQuota.store_id == store_id
            ).first()
            
            summary = await CostControlService._get_or_create_summary(session, store_id)
            if summary is None:
                return {
                    "store_id": str(store_id),
                    "budget": {
                        "monthly_budget": 0,
                        "current_spent": 0,
                        "remaining": 0,
                        "utilization": 0
                    },
                    "ai_messages": {
                        "limit": 0,
                        "sent": 0,
                        "remaining": 0,
                        "can_send": False,
                        "revenue_tier": "none"
                    },
                    "revenue": {
                        "recovered_this_month": 0
                    },
                    "recommendations": [{"type": "critical", "message": "Store has no active billing. Subscription may be cancelled or paused."}]
                }
        
        return {
            "store_id": str(store_id),
            "budget": {
                "monthly_budget": float(quota.monthly_budget) if quota else 7.5,
                "current_spent": float(quota.current_monthly_spent) if quota else 0,
                "remaining": float(quota.monthly_budget - quota.current_monthly_spent) if quota else 7.5,
                "utilization": budget_status.get("budget_utilization", 0)
            },
            "ai_messages": {
                "limit": ai_limit.get("effective_limit", ai_limit.get("limit")),
                "sent": ai_limit["messages_sent"],
                "remaining": ai_limit.get("remaining"),
                "can_send": ai_limit["can_send_ai"],
                "revenue_tier": ai_limit.get("revenue_tier", "medium")
            },
            "revenue": {
                "recovered_this_month": ai_limit.get("recovered_revenue", 0)
            },
            "recommendations": CostControlService._get_recommendations(budget_status, ai_limit)
        }

    @staticmethod
    def _get_recommendations(budget_status: Dict, ai_limit: Dict) -> list:
        """Generate recommendations based on cost control status."""
        recommendations = []
        
        if not budget_status.get("within_budget", True):
            recommendations.append({
                "type": "warning",
                "message": "AI budget exceeded. Consider using templates for non-critical messages."
            })
        
        if budget_status.get("budget_utilization", 0) > 0.6:
            recommendations.append({
                "type": "info",
                "message": "Approaching AI budget limit. Template usage recommended."
            })
        
        if ai_limit.get("revenue_tier") == "low":
            recommendations.append({
                "type": "info",
                "message": "Low revenue recovery. AI message limit reduced to conserve costs."
            })
        
        remaining = ai_limit.get("remaining")
        if remaining is not None and remaining <= 5 and remaining > 0:
            recommendations.append({
                "type": "warning",
                "message": f"Only {remaining} AI messages remaining this month."
            })
        
        if not ai_limit.get("can_send_ai", True):
            recommendations.append({
                "type": "critical",
                "message": "AI message limit reached. All messages will use templates."
            })
        
        return recommendations

    @staticmethod
    async def _get_or_create_summary(session, store_id: UUID) -> Optional[StoreBillingSummary]:
        """Get or create billing summary for current month.
        
        Returns None if the store has a cancelled/paused/expired subscription
        and should not have billing activity.
        """
        # GAP-021: Use subscription period instead of calendar month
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
                logger.info(f"Store {store_id} has non-active subscription ({non_active_sub.status}), not creating billing summary")
                return None
        
        if subscription:
            period_start = subscription.current_period_start
            period_end = subscription.current_period_end
        else:
            # Fallback to calendar month if no subscription
            period_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            period_end = (period_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        summary = session.query(StoreBillingSummary).filter(
            StoreBillingSummary.store_id == store_id,
            StoreBillingSummary.billing_period_start == period_start,
            StoreBillingSummary.status == "open"
        ).first()
        
        if not summary:
            plan = await CostControlService._get_store_plan(session, store_id)
            free_tier = float(plan.free_tier_amount) if plan and plan.has_free_tier else 0.0
            fee_pct = float(plan.revenue_share_percentage) if plan else 2.50
            first_month_free = False
            if plan and plan.first_month_free and subscription:
                from app.services.billing_cycle_manager import BillingCycleManager
                first_month_free = BillingCycleManager._is_first_month_free_active(subscription, plan)
                if first_month_free:
                    free_tier = 0.0
            summary = StoreBillingSummary(
                store_id=store_id,
                billing_period_start=period_start,
                billing_period_end=period_end,
                free_tier_remaining=free_tier,
                fee_percentage=fee_pct,
                first_month_free_active=first_month_free,
            )
            session.add(summary)
            session.commit()
            session.refresh(summary)
        
        return summary

    @staticmethod
    async def _get_store_plan(session, store_id: UUID) -> Optional[Plan]:
        """Get the plan for a store."""
        from app.models.billing import Subscription
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status.in_(["active", "pausing", "pending_cancellation", "pending", "trialing"])
        ).first()
        
        if subscription:
            return session.query(Plan).filter(Plan.id == subscription.plan_id).first()
        
        inactive_subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status.in_(["cancelled", "paused", "expired"])
        ).first()
        
        if inactive_subscription:
            return None
        
        return session.query(Plan).filter(Plan.slug == "starter").first()

    @staticmethod
    async def can_access_feature(store_id: UUID, feature_key: str) -> Dict[str, Any]:
        """Check if store can access a premium feature (V1 Feature Gating).
        
        Features:
        - ab_testing
        - advanced_analytics
        - priority_support
        """
        cache_key = f"{store_id}:{feature_key}"
        cached = _feature_cache.get(cache_key)
        if cached and time.time() - cached[1] < _FEATURE_CACHE_TTL:
            return cached[0]

        with Session(engine) as session:
            plan = await CostControlService._get_store_plan(session, store_id)
            
            if not plan:
                result = {"allowed": False, "plan": "starter", "upgrade_required": True}
                _feature_cache[cache_key] = (result, time.time())
                return result
            
            plan_features = getattr(plan, 'features', {}) or {}
            
            if isinstance(plan_features, str):
                import json
                try:
                    plan_features = json.loads(plan_features)
                except:
                    plan_features = {}
            
            from app.core.billing_constants import get_plan_features
            feature_map = get_plan_features(plan.slug)
            
            allowed = plan_features.get(feature_key, feature_map.get(feature_key, False))
            
            result = {
                "allowed": allowed,
                "plan": plan.slug,
                "upgrade_required": not allowed and plan.slug == 'starter',
                "feature": feature_key
            }
            _feature_cache[cache_key] = (result, time.time())
            return result

    @staticmethod
    async def _get_plan_ai_limit(session, store_id: UUID) -> int:
        """Get the base AI message limit for a store's plan."""
        plan = await CostControlService._get_store_plan(session, store_id)
        
        if plan:
            return plan.ai_messages_limit
        
        return CostControlService.DEFAULT_AI_MESSAGE_LIMIT