"""AI Activity Feed Service

Provides real-time visibility into AI decisions and actions.
Per PRD Section 9: "AI Activity Feed: 'Sent email to John because…'"

Logic:
- Track all AI decisions (send, skip, control group)
- Provide human-readable explanations
- Real-time feed of AI activity
- Filterable by type, date, campaign
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from app.db import engine
from app.core.query_cache import cached_query
import logging

logger = logging.getLogger(__name__)


class ActivityFeedService:
    """
    AI Activity Feed Service
    
    Exposes AI decisions in a user-friendly format for the dashboard.
    """
    
    @staticmethod
    @cached_query(ttl_seconds=300, key_prefix="activity_feed")
    async def get_recent_activity(
        store_id: UUID,
        limit: int = 50,
        activity_type: Optional[str] = None,
        days: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Get recent AI activity for a store.
        
        Returns human-readable activity feed entries.
        
        OPTIMIZED: Uses CTE for efficient query planning and reduced JOIN overhead.
        Leverages covering indexes: idx_ai_decisions_store_created_type_covering,
        idx_messages_decision_id, idx_billing_events_message_id_covering
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)
                
                # Build query based on filters
                type_filter = ""
                params = {
                    "store_id": str(store_id),
                    "start_date": start_date,
                    "limit": limit
                }
                
                if activity_type:
                    type_filter = "AND decision_type = :activity_type"
                    params["activity_type"] = activity_type
                
                # OPTIMIZED QUERY: Uses CTE to filter ai_decisions first, then JOIN
                # This reduces the dataset early and leverages covering indexes
                # Joins campaign_execution to accurately reflect actual execution status
                # Filters out cancelled send decisions - merchants don't need to see these
                result = session.execute(
                    text(f"""
                        WITH recent_decisions AS (
                            -- Filter decisions first using covering index
                            -- Exclude cancelled send decisions as they are internal implementation details
                            SELECT
                                id,
                                decision_type,
                                campaign_type,
                                decision_reason,
                                created_at
                            FROM ai_decisions
                            WHERE store_id = :store_id
                            AND created_at >= :start_date
                            AND decision_type IN ('send', 'skip', 'skip_control_group')
                            {type_filter}
                            ORDER BY created_at DESC
                            LIMIT :limit
                        )
                        SELECT
                            rd.id,
                            rd.decision_type,
                            rd.campaign_type,
                            rd.decision_reason,
                            rd.created_at,
                            c.email as customer_email,
                            c.first_name as customer_first_name,
                            m.id as message_id,
                            m.status as message_status,
                            be.revenue_amount as attributed_revenue,
                            be.created_at as billing_created_at,
                            be.id as billing_id,
                            ce.status as execution_status,
                            ce.scheduled_at as execution_scheduled_at,
                            ce.error_message as execution_error
                        FROM recent_decisions rd
                        LEFT JOIN messages m ON m.decision_id = rd.id
                        LEFT JOIN customers c ON m.customer_id = c.id
                        LEFT JOIN campaign_execution ce ON ce.decision_id = rd.id
                        LEFT JOIN LATERAL (
                            -- Use LATERAL to get only the first billing event per message
                            SELECT revenue_amount, created_at, id
                            FROM billing_events
                            WHERE message_id = m.id
                            LIMIT 1
                        ) be ON true
                        WHERE NOT (rd.decision_type = 'send' AND ce.status = 'cancelled')
                        ORDER BY rd.created_at DESC
                    """),
                    params
                )

                activities = []
                seen_ids = set()  # Track unique decision IDs

                for row in result.fetchall():
                    (
                        decision_id, decision_type, campaign_type, reason, created_at,
                        customer_email, customer_first_name, message_id, message_status,
                        revenue, billing_created_at, billing_id,
                        execution_status, execution_scheduled_at, execution_error
                    ) = row

                    # Skip duplicates (shouldn't happen with CTE, but safety check)
                    if decision_id in seen_ids:
                        continue
                    seen_ids.add(decision_id)

                    # Use billing timestamp if available, otherwise use decision created_at
                    activity_timestamp = billing_created_at or created_at

                    # Create human-readable description based on actual execution status
                    description = ActivityFeedService._create_description(
                        decision_type=decision_type,
                        campaign_type=campaign_type,
                        reason=reason,
                        customer_name=customer_first_name or customer_email or "a customer",
                        revenue=revenue,
                        execution_status=execution_status,
                        execution_scheduled_at=execution_scheduled_at,
                        execution_error=execution_error
                    )

                    # Determine display type based on execution status for send decisions
                    display_type = decision_type
                    display_color = ActivityFeedService._get_color_for_type(decision_type)
                    display_icon = ActivityFeedService._get_icon_for_type(decision_type)

                    if decision_type == "send":
                        if execution_status == "completed":
                            display_type = "send"
                            display_color = "success"
                            display_icon = "📧"
                        elif execution_status == "pending":
                            display_type = "scheduled"
                            display_color = "info"
                            display_icon = "⏰"
                        elif execution_status == "cancelled":
                            display_type = "cancelled"
                            display_color = "default"
                            display_icon = "🚫"
                        elif execution_status == "failed":
                            display_type = "failed"
                            display_color = "error"
                            display_icon = "⚠️"
                        elif execution_status is None:
                            # Legacy: no campaign_execution record
                            display_type = "scheduled"
                            display_color = "info"
                            display_icon = "⏰"

                    activities.append({
                        "id": str(decision_id),
                        "timestamp": activity_timestamp.isoformat() if activity_timestamp else None,
                        "type": display_type,
                        "campaign_type": campaign_type,
                        "customer": {
                            "email": customer_email,
                            "first_name": customer_first_name
                        },
                        "description": description,
                        "decision_reason": reason,
                        "message_id": str(message_id) if message_id else None,
                        "message_status": message_status,
                        "attributed_revenue": float(revenue) if revenue else None,
                        "icon": display_icon,
                        "color": display_color,
                        "execution_status": execution_status
                    })
                
                return activities
                
            except Exception as e:
                logger.error(f"Error getting activity feed: {str(e)}")
                return []
    
    @staticmethod
    def _create_description(
        decision_type: str,
        campaign_type: str,
        reason: str,
        customer_name: str,
        revenue: Optional[float] = None,
        execution_status: Optional[str] = None,
        execution_scheduled_at: Optional[datetime] = None,
        execution_error: Optional[str] = None
    ) -> str:
        """Create human-readable description of AI activity."""

        campaign_names = {
            "cart_abandonment": "cart abandonment",
            "browse_abandonment": "browse abandonment",
            "post_purchase": "post-purchase follow-up",
            "re_engagement": "re-engagement",
            "repeat_purchase": "repeat purchase"
        }

        campaign_name = campaign_names.get(campaign_type, campaign_type)

        if decision_type == "send":
            # Determine description based on actual execution status
            if execution_status == "completed":
                if revenue:
                    return f"Sent {campaign_name} email to {customer_name} — recovered ${revenue:.2f}!"
                else:
                    return f"Sent {campaign_name} email to {customer_name}"
            elif execution_status == "pending":
                scheduled_str = ""
                if execution_scheduled_at:
                    scheduled_str = f" (sending at {execution_scheduled_at.strftime('%H:%M')})"
                return f"Scheduled {campaign_name} email to {customer_name}{scheduled_str}"
            elif execution_status == "cancelled":
                cancel_reason = execution_error or reason or "superseded by newer event"
                return f"Cancelled {campaign_name} email to {customer_name} — {cancel_reason}"
            elif execution_status == "failed":
                fail_reason = execution_error or reason or "execution failed"
                return f"Failed to send {campaign_name} email to {customer_name} — {fail_reason}"
            else:
                # Legacy or unknown status: treat as scheduled
                return f"Scheduled {campaign_name} email to {customer_name}"

        elif decision_type == "skip":
            if "control group" in reason.lower():
                return f"Skipped {customer_name} — in control group (A/B testing)"
            elif "fatigue" in reason.lower():
                return f"Skipped {customer_name} — already received messages recently"
            elif "consent" in reason.lower() or "opted out" in reason.lower() or "marketing" in reason.lower():
                return f"Skipped {customer_name} — no marketing consent"
            elif "missing customer id" in reason.lower():
                return f"Skipped {customer_name} — customer ID not found in event data"
            elif "missing order id" in reason.lower():
                return f"Skipped {customer_name} — order ID not found in purchase event"
            elif "missing store id" in reason.lower():
                return f"Skipped {customer_name} — store ID not found in context"
            elif "no prior message" in reason.lower():
                return f"Skipped {customer_name} — no email sent to attribute revenue to"
            elif "store is paused" in reason.lower():
                return f"Skipped {customer_name} — AI agent is paused"
            elif "ai not enabled" in reason.lower() or "ai disabled" in reason.lower():
                return f"Skipped {customer_name} — AI not enabled for this store"
            elif "no eligible campaigns" in reason.lower():
                return f"Skipped {customer_name} — no matching campaign for current state"
            elif "cooldown" in reason.lower():
                return f"Skipped {customer_name} — in post-purchase cooldown period"
            else:
                return f"Skipped {customer_name} — {reason}"

        elif decision_type == "skip_control_group":
            return f"Held back message to {customer_name} for A/B testing (control group)"

        elif decision_type == "revenue_attribution":
            if revenue:
                return f"Revenue attributed to AI — ${revenue:.2f} recovered from {customer_name}"
            else:
                return f"Purchase completed by {customer_name} — revenue attributed to AI"

        else:
            return f"{decision_type}: {campaign_name} for {customer_name}"
    
    @staticmethod
    def _get_icon_for_type(decision_type: str) -> str:
        """Get icon for activity type."""
        icons = {
            "send": "📧",
            "skip": "⏭️",
            "skip_control_group": "🧪",
            "decision": "🤖"
        }
        return icons.get(decision_type, "📋")
    
    @staticmethod
    def _get_color_for_type(decision_type: str) -> str:
        """Get color for activity type."""
        colors = {
            "send": "success",
            "skip": "warning",
            "skip_control_group": "info",
            "decision": "default"
        }
        return colors.get(decision_type, "default")

    @staticmethod
    async def record_customer_activity(
        customer_id: UUID,
        activity_type: str,
        activity_data: Dict[str, Any] = None
    ):
        """
        Record customer activity and update last_activity_at timestamp.
        Also updates last_order_at for purchase events.

        Args:
            customer_id: Customer UUID
            activity_type: Type of activity (product_view, add_to_cart, checkout_started, purchase_completed, etc.)
            activity_data: Optional additional activity data
        """
        # Validate activity type
        valid_activity_types = {
            "product_view", "add_to_cart", "cart_updated", "checkout_started",
            "checkout_updated", "purchase_completed", "order_created",
            "customer_created", "email_open", "email_click"
        }

        if activity_type not in valid_activity_types:
            logger.warning(f"Invalid activity type: {activity_type}")
            return

        try:
            with Session(engine) as session:
                # First verify customer exists
                result = session.execute(
                    text("SELECT id FROM customers WHERE id = :customer_id"),
                    {"customer_id": str(customer_id)}
                )
                if not result.fetchone():
                    logger.warning(f"Customer not found for activity recording: {customer_id}")
                    return

                # Update last_activity_at
                session.execute(
                    text("""
                        UPDATE customers
                        SET last_activity_at = NOW(),
                            updated_at = NOW()
                        WHERE id = :customer_id
                    """),
                    {"customer_id": str(customer_id)}
                )

                # Update last_order_at for purchase events
                if activity_type in ("purchase_completed", "order_created"):
                    session.execute(
                        text("""
                            UPDATE customers
                            SET last_order_at = NOW()
                            WHERE id = :customer_id
                        """),
                        {"customer_id": str(customer_id)}
                    )

                session.commit()

                logger.info(
                    f"Recorded activity for customer {customer_id}: {activity_type}"
                )

        except Exception as e:
            logger.error(f"Error recording customer activity: {e}", exc_info=True)
            # Don't raise - activity tracking should not break event processing

    @staticmethod
    async def get_activity_summary(store_id: UUID, days: int = 7) -> Dict[str, Any]:
        """
        Get summary statistics of AI activity.

        Returns counts by type and recent highlights.
        Only counts campaigns that were actually completed (sent), not scheduled.
        """
        with Session(engine) as session:
            try:
                start_date = datetime.utcnow() - timedelta(days=days)

                # Count only actually completed send decisions (not scheduled/cancelled/failed)
                result = session.execute(
                    text("""
                        SELECT
                            ad.decision_type,
                            COUNT(*) as count
                        FROM ai_decisions ad
                        LEFT JOIN campaign_execution ce ON ce.decision_id = ad.id
                        WHERE ad.store_id = :store_id
                        AND ad.created_at >= :start_date
                        AND (
                            ad.decision_type != 'send'
                            OR ce.status = 'completed'
                            OR ce.status IS NULL
                        )
                        GROUP BY ad.decision_type
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date
                    }
                )

                counts = {}
                for row in result.fetchall():
                    decision_type, count = row
                    counts[decision_type] = count

                # Get total attributed revenue from messages
                revenue_result = session.execute(
                    text("""
                        SELECT COALESCE(SUM(be.revenue_amount), 0)
                        FROM messages m
                        JOIN billing_events be ON m.id = be.message_id
                        WHERE m.store_id = :store_id
                        AND m.created_at >= :start_date
                    """),
                    {
                        "store_id": str(store_id),
                        "start_date": start_date
                    }
                )

                total_revenue = float(revenue_result.scalar() or 0)

                return {
                    "period_days": days,
                    "total_decisions": sum(counts.values()),
                    "messages_sent": counts.get("send", 0),
                    "messages_skipped": counts.get("skip", 0) + counts.get("skip_control_group", 0),
                    "control_group_exclusions": counts.get("skip_control_group", 0),
                    "total_recovered_revenue": round(total_revenue, 2),
                    "breakdown": counts
                }
                
            except Exception as e:
                logger.error(f"Error getting activity summary: {str(e)}")
                return {"error": str(e)}
    
    @staticmethod
    async def get_realtime_activity_stream(store_id: UUID, last_id: Optional[str] = None):
        """
        Get new activity since last check (for polling-based real-time updates).
        
        Returns only activities newer than last_id.
        """
        with Session(engine) as session:
            try:
                if last_id:
                    result = session.execute(
                        text("""
                            SELECT created_at FROM ai_decisions WHERE id = :last_id
                        """),
                        {"last_id": last_id}
                    )
                    row = result.fetchone()
                    if row:
                        last_timestamp = row[0]
                    else:
                        last_timestamp = datetime.utcnow() - timedelta(minutes=5)
                else:
                    last_timestamp = datetime.utcnow() - timedelta(minutes=5)
                
                result = session.execute(
                    text("""
                        SELECT
                            ad.id,
                            ad.decision_type,
                            ad.campaign_type,
                            ad.decision_reason,
                            ad.created_at,
                            c.email as customer_email,
                            c.first_name as customer_first_name
                        FROM ai_decisions ad
                        LEFT JOIN messages m ON m.decision_id = ad.id
                        LEFT JOIN customers c ON m.customer_id = c.id
                        LEFT JOIN campaign_execution ce ON ce.decision_id = ad.id
                        WHERE ad.store_id = :store_id
                        AND ad.created_at > :last_timestamp
                        -- Only show actually sent messages or skip decisions
                        AND (
                            ad.decision_type = 'skip'
                            OR ad.decision_type = 'skip_control_group'
                            OR (m.status = 'sent' AND m.sent_at IS NOT NULL)
                            OR (ce.status = 'completed' AND ce.executed_at IS NOT NULL)
                        )
                        ORDER BY ad.created_at DESC
                    """),
                    {
                        "store_id": str(store_id),
                        "last_timestamp": last_timestamp
                    }
                )
                
                new_activities = []
                for row in result.fetchall():
                    decision_id, decision_type, campaign_type, reason, created_at, email, first_name = row
                    
                    description = ActivityFeedService._create_description(
                        decision_type=decision_type,
                        campaign_type=campaign_type,
                        reason=reason,
                        customer_name=first_name or email or "a customer"
                    )
                    
                    new_activities.append({
                        "id": str(decision_id),
                        "timestamp": created_at.isoformat() if created_at else None,
                        "type": decision_type,
                        "description": description,
                        "icon": ActivityFeedService._get_icon_for_type(decision_type)
                    })
                
                return new_activities
                
            except Exception as e:
                logger.error(f"Error getting realtime activity: {str(e)}")
                return []