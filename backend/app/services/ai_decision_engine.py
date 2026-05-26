from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List
import uuid
from uuid import UUID
import logging
import asyncio

# Note: campaign_deduplication_service removed - superseding handles deduplication now
from app.services.payload_normalizer import PayloadNormalizer
from app.services.redaction_guard import RedactionGuard
from app.core.config import settings

logger = logging.getLogger(__name__)

class DecisionType(Enum):
    SEND = "send"
    SKIP = "skip"

class CampaignType(Enum):
    CART_ABANDONMENT = "cart_abandonment"
    CHECKOUT_ABANDONMENT = "checkout_abandonment"
    BROWSE_ABANDONMENT = "browse_abandonment"
    RE_ENGAGEMENT = "re_engagement"
    POST_PURCHASE = "post_purchase"

class AIDecisionEngine:
    CAMPAIGN_PREFERENCE_MAP = {
        "cart_abandonment": "cart_abandonment",
        "checkout_abandonment": "cart_abandonment",
        "browse_abandonment": "browse_abandonment",
        "post_purchase": "post_purchase",
        "re_engagement": "repeat_purchase",
    }

    CAMPAIGN_DEDUP_CONFIG = {
        "checkout_abandonment": {
            "resource_key": "cart_token",
            "window_hours_env": "CAMPAIGN_DEDUP_CHECKOUT_ABANDONMENT_WINDOW_HOURS",
            "window_hours": 0,
            "event_types": ["checkout_started", "checkout_updated"],
        },
        "cart_abandonment": {
            "resource_key": "cart_token",
            "window_hours_env": "CAMPAIGN_DEDUP_CART_ABANDONMENT_WINDOW_HOURS",
            "window_hours": 0,
            "event_types": ["add_to_cart", "cart_updated"],
        },
        "browse_abandonment": {
            "resource_keys": ["customer_id", "product_id"],
            "window_hours_env": "CAMPAIGN_DEDUP_BROWSE_ABANDONMENT_WINDOW_HOURS",
            "window_hours": 0,
            "event_types": ["product_view", "product_viewed"],
        },
        "post_purchase": {
            "resource_key": "id",
            "window_hours_env": "CAMPAIGN_DEDUP_POST_PURCHASE_WINDOW_HOURS",
            "window_hours": 0,
            "event_types": ["purchase_completed", "order_created"],
        },
    }

    def __init__(self, db_service, ai_service):
        self.db = db_service
        self.ai = ai_service
        self.learning_cache = {}

    async def process_event(self, event_record) -> Optional[Dict[str, Any]]:
        """Process an event and make a decision"""
        event_id = event_record.id if hasattr(event_record, 'id') else event_record.get('id')
        event_type = event_record.event_type if hasattr(event_record, 'event_type') else event_record.get('event_type')
        logger.debug(f"[DEBUG] AIDecisionEngine.process_event START: event_id={event_id}, event_type={event_type}")
        
        # Build context from event record
        logger.debug(f"[DEBUG] Building context from event: {event_id}")
        context = await self._build_context_from_event(event_record)
        if not context:
            logger.warning(f"[DEBUG] Failed to build context for event: {event_id}")
            return None
        logger.debug(f"[DEBUG] Context built successfully: customer_id={context.get('customer', {}).get('id')}, store_id={context.get('store', {}).get('id')}")

        # Make decision based on context
        logger.debug(f"[DEBUG] Calling make_decision with built context")
        decision = await self.make_decision(context)
        logger.debug(f"[DEBUG] make_decision returned: {decision}")
        return decision

    async def _build_context_from_event(self, event_record) -> Optional[Dict[str, Any]]:
        """Build decision context from an event record"""
        logger.debug(f"[DEBUG] _build_context_from_event START")
        try:
            # Extract event data
            event_type = event_record.event_type if hasattr(event_record, 'event_type') else event_record.get('event_type')
            store_id = event_record.store_id if hasattr(event_record, 'store_id') else event_record.get('store_id')
            customer_id = event_record.customer_id if hasattr(event_record, 'customer_id') else event_record.get('customer_id')
            payload = event_record.payload if hasattr(event_record, 'payload') else event_record.get('payload', {})
            occurred_at = event_record.occurred_at if hasattr(event_record, 'occurred_at') else event_record.get('occurred_at')
            
            logger.debug(f"[DEBUG] Extracted from event: event_type={event_type}, store_id={store_id}, customer_id={customer_id}")

            if not store_id or not customer_id:
                logger.warning(f"[DEBUG] Missing store_id or customer_id: store_id={store_id}, customer_id={customer_id}")
                return None

            # Get store info
            logger.debug(f"[DEBUG] Getting store info for store_id={store_id}")
            store = await self._get_store_info(store_id)
            logger.debug(f"[DEBUG] Store info retrieved: id={store.get('id')}, status={store.get('status')}")

            # Get customer info
            logger.debug(f"[DEBUG] Getting customer info for customer_id={customer_id}")
            customer = await self._get_customer_info(customer_id)
            logger.debug(f"[DEBUG] Customer info retrieved: id={customer.get('id')}, email={customer.get('email')}, email_opt_in={customer.get('email_opt_in')}")
            
            if customer.get("redacted_at"):
                logger.info(f"Skipping context build for redacted customer {customer_id}")
                return None
            
            # Enhance customer data with payload data if available
            # Use PayloadNormalizer to handle both webhook and storefront event formats
            customer_payload = PayloadNormalizer.get_customer_data(payload) if isinstance(payload, dict) else {}
            if customer_payload:
                logger.debug(f"[DEBUG] Enhancing customer data with payload: {customer_payload}")
                if not customer.get('first_name') and customer_payload.get('first_name'):
                    customer['first_name'] = customer_payload.get('first_name')
                    logger.debug(f"[DEBUG] Updated first_name from payload: {customer['first_name']}")
                if not customer.get('last_name') and customer_payload.get('last_name'):
                    customer['last_name'] = customer_payload.get('last_name')
                    logger.debug(f"[DEBUG] Updated last_name from payload: {customer['last_name']}")
                if not customer.get('email') and customer_payload.get('email'):
                    customer['email'] = customer_payload.get('email')
                    logger.debug(f"[DEBUG] Updated email from payload: {customer['email']}")
                # Also update customer_id if available from storefront events
                if not customer.get('id') and customer_payload.get('id'):
                    customer['id'] = str(customer_payload.get('id'))
                    logger.debug(f"[DEBUG] Updated customer id from payload: {customer['id']}")

            # Get behavioral data
            logger.debug(f"[DEBUG] Getting behavioral data for customer_id={customer_id}, store_id={store_id}")
            behavioral = await self._get_behavioral_data(customer_id, store_id)
            logger.debug(f"[DEBUG] Behavioral data retrieved: recent_events={list(behavioral.get('recent_events', {}).keys())}")

            # Get fatigue data
            logger.debug(f"[DEBUG] Getting fatigue data for customer_id={customer_id}, store_id={store_id}")
            fatigue = await self._get_fatigue_data(customer_id, store_id)
            logger.debug(f"[DEBUG] Fatigue data retrieved: messages_24h={fatigue.get('messages_24h')}, messages_7d={fatigue.get('messages_7d')}")

            # Get email preferences for this customer+store
            email_preferences = await self._get_email_preferences(customer_id, store_id)

            # Use the event's actual occurred_at time for the timestamp
            event_timestamp = occurred_at.isoformat() if occurred_at else datetime.utcnow().isoformat()

            context = {
                "trigger_event": {
                    "event_type": event_type,
                    "payload": payload,
                    "timestamp": event_timestamp
                },
                "customer": customer,
                "store": store,
                "behavioral": behavioral,
                "fatigue": fatigue,
                "email_preferences": email_preferences,
                "timestamp": datetime.utcnow().isoformat()
            }
            logger.debug(f"[DEBUG] Context built successfully with all components")
            return context
        except Exception as e:
            logger.error(f"[DEBUG] Error building context from event: {e}", exc_info=True)
            return None

    async def _get_store_info(self, store_id) -> Dict[str, Any]:
        """Get store information"""
        try:
            from app.services.database_service import db_service
            store = await db_service.get_store(UUID(str(store_id)))
            if store:
                from app.services.shopify_token_service import ShopifyTokenService
                valid_token = await ShopifyTokenService.get_valid_access_token(store.id)
                return {
                    "id": str(store.id),
                    "name": store.name,
                    "domain": store.domain,
                    "status": store.status if hasattr(store, 'status') else "active",
                    "paused": store.paused if hasattr(store, 'paused') else False,
                    "frequency_caps": store.frequency_caps if hasattr(store, 'frequency_caps') else {"daily": settings.DEFAULT_FREQUENCY_CAPS_DAILY, "weekly": settings.DEFAULT_FREQUENCY_CAPS_WEEKLY},
                    "access_token": valid_token
                }
        except Exception as e:
            logger.error(f"Error getting store info: {e}")
        return {"id": str(store_id), "status": "active", "paused": False}

    async def _get_customer_info(self, customer_id) -> Dict[str, Any]:
        """Get customer information"""
        try:
            from app.services.database_service import db_service
            customer = await db_service.get_customer(UUID(str(customer_id)))
            if customer:
                if RedactionGuard.is_customer_object_redacted(customer):
                    logger.info(f"Skipping decision for redacted customer {customer_id}")
                    return {"id": str(customer.id), "redacted_at": customer.redacted_at.isoformat() if customer.redacted_at else None}
                return {
                    "id": str(customer.id),
                    "email": customer.email,
                    "first_name": customer.first_name,
                    "last_name": customer.last_name,
                    "email_opt_in": customer.email_opt_in if hasattr(customer, 'email_opt_in') else True,
                    "days_since_last_order": customer.days_since_last_order if hasattr(customer, 'days_since_last_order') else 999
                }
        except Exception as e:
            logger.error(f"Error getting customer info: {e}")
        return {"id": str(customer_id), "email_opt_in": True}

    async def _get_behavioral_data(self, customer_id, store_id) -> Dict[str, Any]:
        """Get customer behavioral data"""
        try:
            from app.services.database_service import DatabaseService
            # Get recent events - method signature: get_customer_events(customer_id, limit=50, start_time=None)
            recent_events = await DatabaseService.get_customer_events(
                str(customer_id),
                limit=50
            )

            # Get email engagement - try to get from database or return defaults
            email_engagement = {"opens_7d": 0, "clicks_7d": 0}
            try:
                # Try to get from messages table
                from app.db import engine
                from sqlalchemy import text
                with engine.connect() as conn:
                    result = conn.execute(text("""
                        SELECT 
                            COUNT(CASE WHEN opened_at IS NOT NULL THEN 1 END) as opens,
                            COUNT(CASE WHEN clicked_at IS NOT NULL THEN 1 END) as clicks
                        FROM messages
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND sent_at >= NOW() - INTERVAL '7 days'
                    """), {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id)
                    })
                    row = result.fetchone()
                    if row:
                        email_engagement = {"opens_7d": row[0] or 0, "clicks_7d": row[1] or 0}
            except Exception as ee:
                logger.debug(f"Could not get email engagement stats: {ee}")

            return {
                "recent_events": self._categorize_events(recent_events),
                "email_engagement": email_engagement
            }
        except Exception as e:
            logger.error(f"Error getting behavioral data: {e}")
        return {"recent_events": {}, "email_engagement": {"opens_7d": 0, "clicks_7d": 0}}

    def _categorize_events(self, events) -> Dict[str, List]:
        """Categorize events by type"""
        categorized = {}
        for event in events:
            event_type = event.event_type if hasattr(event, 'event_type') else event.get('event_type')
            if event_type:
                if event_type not in categorized:
                    categorized[event_type] = []
                categorized[event_type].append(event)
        return categorized

    async def _get_fatigue_data(self, customer_id, store_id) -> Dict[str, int]:
        """Get customer fatigue data"""
        try:
            from app.db import engine
            from sqlalchemy import text
            with engine.connect() as conn:
                # Count messages in last 24 hours
                result_24h = conn.execute(text("""
                    SELECT COUNT(*) as count
                    FROM messages
                    WHERE customer_id = :customer_id
                    AND store_id = :store_id
                    AND sent_at >= NOW() - INTERVAL '24 hours'
                """), {
                    "customer_id": str(customer_id),
                    "store_id": str(store_id)
                })
                row_24h = result_24h.fetchone()
                messages_24h = row_24h[0] if row_24h else 0

                # Count messages in last 7 days
                result_7d = conn.execute(text("""
                    SELECT COUNT(*) as count
                    FROM messages
                    WHERE customer_id = :customer_id
                    AND store_id = :store_id
                    AND sent_at >= NOW() - INTERVAL '7 days'
                """), {
                    "customer_id": str(customer_id),
                    "store_id": str(store_id)
                })
                row_7d = result_7d.fetchone()
                messages_7d = row_7d[0] if row_7d else 0

                return {"messages_24h": messages_24h, "messages_7d": messages_7d}
        except Exception as e:
            logger.error(f"Error getting fatigue data: {e}")
        return {"messages_24h": 0, "messages_7d": 0}

    async def _get_email_preferences(self, customer_id, store_id) -> Dict[str, Any]:
        try:
            from app.db import engine
            from sqlalchemy import text

            def _query():
                with engine.connect() as conn:
                    result = conn.execute(text("""
                        SELECT cart_abandonment, browse_abandonment, post_purchase,
                               repeat_purchase, marketing, all_marketing
                        FROM email_preferences
                        WHERE customer_id = :customer_id AND store_id = :store_id
                    """), {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id)
                    })
                    return result.fetchone()

            row = await asyncio.to_thread(_query)
            if row:
                return {
                    "cart_abandonment": row[0] if row[0] is not None else True,
                    "browse_abandonment": row[1] if row[1] is not None else True,
                    "post_purchase": row[2] if row[2] is not None else True,
                    "repeat_purchase": row[3] if row[3] is not None else True,
                    "marketing": row[4] if row[4] is not None else True,
                    "all_marketing": row[5] if row[5] is not None else True,
                }
        except Exception as e:
            logger.error(f"Error getting email preferences: {e}")
        return {}

    async def make_decision(self, context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Make autonomous decision based on context"""
        store_context = context.get("store", {})
        customer_context = context.get("customer", {})
        trigger_event = context.get("trigger_event", {})
        logger.info(f"[DECISION] make_decision START for event_type={trigger_event.get('event_type')}, customer_id={customer_context.get('id')}")
        
        from app.services.platform_safety_service import PlatformSafetyService
        if await PlatformSafetyService.is_system_paused():
            logger.info("System is paused, skipping decision")
            return None
        logger.debug(f"[DEBUG] Context summary: store_id={store_context.get('id')}, customer_id={customer_context.get('id')}, event_type={trigger_event.get('event_type')}")
        logger.debug(f"[DEBUG] Full context keys: store={list(store_context.keys())}, customer={list(customer_context.keys())}, trigger_event={list(trigger_event.keys())}")

        # Check if AI is enabled for this store
        store_status = store_context.get("status")
        store_paused = store_context.get("paused", False)
        logger.debug(f"[DEBUG] Store status check: status={store_status}, paused={store_paused}")
        if store_status != "active" or store_paused:
            logger.debug(f"[DEBUG] Store not active or paused (status={store_status}, paused={store_paused}), returning None")
            return None

        # Determine campaign type based on trigger event
        logger.debug(f"[DEBUG] Determining campaign type from context")
        campaign_type = await self._determine_campaign_type(context)
        if not campaign_type:
            logger.debug(f"[DEBUG] No campaign type determined, returning None")
            return None
        logger.info(f"[DECISION] Campaign type: {campaign_type.value}")

        # Check control group assignment (NEW: A/B testing)
        customer_id = customer_context.get("id")
        store_id = store_context.get("id")
        event_type = trigger_event.get("event_type")
        logger.debug(f"[DEBUG] Control group check: customer_id={customer_id}, store_id={store_id}")

        if customer_id and store_id:
            from app.services.control_group_service import ControlGroupService
            from app.db import engine as db_engine
            from sqlalchemy import text as sa_text
            from sqlalchemy.orm import Session as SaSession

            traffic_allocation = None
            try:
                with SaSession(db_engine) as session:
                    exp_row = session.execute(
                        sa_text("SELECT traffic_allocation FROM experiments WHERE store_id = :store_id AND status = 'running' LIMIT 1"),
                        {"store_id": str(store_id)}
                    ).fetchone()
                    if exp_row:
                        traffic_allocation = exp_row[0]
            except Exception as e:
                logger.warning(f"Failed to lookup experiment traffic_allocation: {e}")

            is_control = ControlGroupService.is_control_group(str(customer_id), str(store_id), traffic_allocation=traffic_allocation)
            logger.info(f"[DECISION] Control group: is_control={is_control}, customer_id={customer_id}, traffic_allocation={traffic_allocation}")

            if is_control:
                logger.debug(f"[DEBUG] Customer in control group, recording skip decision")
                control_pct = (100 - traffic_allocation) if traffic_allocation is not None else ControlGroupService.CONTROL_GROUP_PERCENTAGE

                try:
                    from app.services.experiment_stats_service import ExperimentStatsService
                    await ExperimentStatsService.record_user_entered(
                        store_id=UUID(store_id),
                        customer_id=UUID(customer_id)
                    )
                except Exception as e:
                    logger.warning(f"Failed to record control user entry in experiment: {e}")

                await ControlGroupService.record_control_group_decision(
                    UUID(customer_id),
                    UUID(store_id),
                    "skip",
                    campaign_type.value,
                    "Customer in control group - no AI message sent"
                )

                return self._create_skip_decision(
                    context,
                    campaign_type,
                    f"Control group: Customer in {control_pct}% holdout group for A/B testing"
                )

        else:
            logger.warning(f"[DEBUG] Missing customer_id or store_id for control group check: customer_id={customer_id}, store_id={store_id}")

        # Note: Campaign deduplication (cooldown period) removed
        # Superseding in event_processor now handles deduplication by cancelling old campaigns
        # This ensures fresh context and simpler logic
        logger.debug(f"[DEBUG] Skipping deduplication check - handled by superseding in event_processor")

        # Check if higher priority campaign is already pending
        logger.debug(f"[DEBUG] Checking for higher priority pending campaigns")
        priority_check = await self._check_higher_priority_pending(
            customer_id=customer_id,
            store_id=store_id,
            new_campaign_type=campaign_type.value
        )
        logger.info(f"[DECISION] Priority check: should_create={priority_check.get('should_create')}, reason={priority_check.get('reason', 'N/A')}")

        if not priority_check["should_create"]:
            logger.debug(f"[DEBUG] Higher priority campaign pending, creating skip decision")
            return self._create_skip_decision(
                context,
                campaign_type,
                priority_check["reason"]
            )

        # Check fatigue limits
        logger.debug(f"[DEBUG] Checking fatigue limits")
        fatigue_ok = await self._check_fatigue_limits(context)
        logger.info(f"[DECISION] Fatigue check: ok={fatigue_ok}")
        if not fatigue_ok:
            logger.debug(f"[DEBUG] Fatigue limits exceeded, creating skip decision")
            return self._create_skip_decision(
                context,
                campaign_type,
                "Customer fatigue limits exceeded"
            )

        # Check if a campaign of the same type was already sent for the same resource within the time window
        already_sent = await self._check_campaign_already_sent(
            store_id=store_id,
            campaign_type=campaign_type.value if campaign_type else None,
            customer_id=customer_id,
            payload=trigger_event.get("payload", {}),
            window_hours=24
        )
        if already_sent:
            logger.info(f"[DECISION] Campaign already sent for this resource in past 24h, skipping")
            return self._create_skip_decision(
                context,
                campaign_type,
                f"{campaign_type.value} email already sent for this resource in past 24h"
            )

        # Apply business rules
        logger.debug(f"[DEBUG] Applying business rules for campaign_type={campaign_type.value}")
        should_send = await self._apply_business_rules(context, campaign_type)
        logger.info(f"[DECISION] Business rules: should_send={should_send}, campaign_type={campaign_type.value}")
        if not should_send:
            logger.info(f"[DECISION] SKIPPED: Business rules indicate not to send for campaign_type={campaign_type.value}")
            return self._create_skip_decision(
                context,
                campaign_type,
                "Business rules indicate not to send"
            )

        # Note: Recording campaign trigger for deduplication removed
        # The campaign_execution table tracks scheduled campaigns
        # Superseding handles preventing duplicates
        logger.debug(f"[DEBUG] Campaign will be scheduled by campaign_scheduler")

        if customer_id and store_id:
            try:
                from app.services.experiment_stats_service import ExperimentStatsService
                await ExperimentStatsService.record_user_entered(
                    store_id=UUID(store_id),
                    customer_id=UUID(customer_id)
                )
            except Exception as e:
                logger.warning(f"Failed to record user entry in experiment: {e}")

        return await self._create_send_decision(context, campaign_type)
    
    async def _determine_campaign_type(self, context: Dict) -> Optional[CampaignType]:
        """Determine which campaign type to trigger"""
        trigger_event = context.get("trigger_event", {})
        event_type = trigger_event.get("event_type")

        behavioral = context.get("behavioral", {})
        recent_events = behavioral.get("recent_events", {})

        if event_type in ("add_to_cart", "cart_updated"):
            return CampaignType.CART_ABANDONMENT

        elif event_type in ("checkout_started", "checkout_updated"):
            return CampaignType.CHECKOUT_ABANDONMENT

        elif event_type == "purchase_completed":
            return CampaignType.POST_PURCHASE

        elif event_type == "product_view":
            store = context.get("store", {})
            store_id = store.get("id")
            if store_id:
                from app.services.cost_control_service import CostControlService
                from uuid import UUID as UUIDType
                try:
                    feature_check = await CostControlService.can_access_feature(
                        UUIDType(str(store_id)), "browse_abandonment"
                    )
                    if not feature_check.get("allowed", False):
                        logger.info(f"Skipping browse_abandonment for store {store_id}: plan does not support it")
                        return None
                except Exception as e:
                    logger.warning(f"Error checking browse_abandonment feature access: {e}")
            return CampaignType.BROWSE_ABANDONMENT

        return None

    async def _check_campaign_already_sent(self, store_id, campaign_type, customer_id, payload, window_hours=24):
        """Check if a campaign of the same type was already sent for the same resource within the time window."""
        if not campaign_type:
            return False

        config = self.CAMPAIGN_DEDUP_CONFIG.get(campaign_type)
        if not config:
            return False

        resource_key = config.get("resource_key")
        resource_keys = config.get("resource_keys")
        event_types = config.get("event_types", [])
        window = config.get("window_hours", window_hours)

        env_key = config.get("window_hours_env")
        if env_key:
            try:
                from app.core.config import settings
                env_value = getattr(settings, env_key, None)
                if env_value is not None:
                    window = int(env_value)
            except Exception:
                pass

        def _sync():
            try:
                from sqlalchemy import text
                from app.db import engine
                from datetime import datetime, timedelta, timezone

                cutoff = datetime.now(timezone.utc) - timedelta(hours=window)

                with engine.connect() as conn:
                    if resource_keys:
                        conditions = ["e.store_id = :store_id"]
                        params = {"store_id": str(store_id), "cutoff": cutoff, "event_types": event_types}

                        for key in resource_keys:
                            if key == "customer_id":
                                if not customer_id:
                                    return False
                                conditions.append("e.customer_id = :customer_id")
                                params["customer_id"] = str(customer_id)
                            else:
                                value = payload.get(key) if payload else None
                                if not value:
                                    return False
                                conditions.append(f"e.payload->>'{key}' = :{key}")
                                params[key] = str(value)

                        where_clause = " AND ".join(conditions)
                        result = conn.execute(text(f"""
                            SELECT COUNT(*) FROM campaign_execution ce
                            JOIN ai_decisions ad ON ce.decision_id = ad.id
                            JOIN ai_contexts ac ON ad.context_id = ac.id
                            JOIN events e ON ac.trigger_event_id = e.id
                            WHERE {where_clause}
                              AND e.event_type = ANY(:event_types)
                              AND ce.status IN ('sent', 'completed', 'processing')
                              AND ce.created_at > :cutoff
                        """), params)
                    elif resource_key:
                        resource_value = payload.get(resource_key) if payload else None
                        if not resource_value:
                            return False

                        result = conn.execute(text("""
                            SELECT COUNT(*) FROM campaign_execution ce
                            JOIN ai_decisions ad ON ce.decision_id = ad.id
                            JOIN ai_contexts ac ON ad.context_id = ac.id
                            JOIN events e ON ac.trigger_event_id = e.id
                            WHERE e.store_id = :store_id
                              AND e.payload->>:resource_key = :resource_value
                              AND e.event_type = ANY(:event_types)
                              AND ce.status IN ('sent', 'completed', 'processing')
                              AND ce.created_at > :cutoff
                        """), {
                            "store_id": str(store_id),
                            "resource_key": resource_key,
                            "resource_value": str(resource_value),
                            "event_types": event_types,
                            "cutoff": cutoff
                        })
                    else:
                        return False

                    count = result.scalar()
                    return count > 0
            except Exception as e:
                logger.error(f"Error checking campaign already sent: {e}")
                return False

        return await asyncio.to_thread(_sync)

    async def _check_fatigue_limits(self, context: Dict) -> bool:
        """Check if customer is within fatigue limits"""
        fatigue = context.get("fatigue", {})
        store = context.get("store", {})

        frequency_caps = store.get("frequency_caps", {}) if store else {}
        max_24h_raw = frequency_caps.get("daily", settings.DEFAULT_FREQUENCY_CAPS_DAILY)
        max_7d_raw = frequency_caps.get("weekly", settings.DEFAULT_FREQUENCY_CAPS_WEEKLY)
        max_24h = int(max_24h_raw) if max_24h_raw is not None else settings.DEFAULT_FREQUENCY_CAPS_DAILY
        max_7d = int(max_7d_raw) if max_7d_raw is not None else settings.DEFAULT_FREQUENCY_CAPS_WEEKLY

        return (fatigue.get("messages_24h", 0) < max_24h and
                fatigue.get("messages_7d", 0) < max_7d)
    
    async def _apply_business_rules(self, context: Dict, campaign_type: CampaignType) -> bool:
        """Apply business rules to determine if message should be sent"""
        logger.debug(f"[DEBUG] _apply_business_rules START: campaign_type={campaign_type.value}")
        
        customer = context.get("customer", {})
        store = context.get("store", {})
        trigger_event = context.get("trigger_event", {})
        behavioral = context.get("behavioral", {})
        recent_events = behavioral.get("recent_events", {})
        
        logger.debug(f"[DEBUG] Business rules input: customer_id={customer.get('id')}, email_opt_in={customer.get('email_opt_in')}, event_type={trigger_event.get('event_type')}")

        # Rule 0: Check granular email preferences for this campaign type
        # Note: Granular preferences (browse_abandonment, cart_abandonment, etc.) take precedence
        # over the general marketing/all_marketing flags. A customer with marketing=False but
        # browse_abandonment=True will still receive browse abandonment emails. This is intentional:
        # granular opt-in overrides general opt-out, allowing customers to fine-tune their preferences.
        email_preferences = context.get("email_preferences", {})
        logger.debug(f"[DEBUG] Rule 0 - Granular email preference check: campaign_type={campaign_type.value}, preferences={email_preferences}")

        preference_field = self.CAMPAIGN_PREFERENCE_MAP.get(campaign_type.value)
        if preference_field and not email_preferences.get(preference_field, True):
            logger.debug(f"[DEBUG] Rule 0 FAILED: Customer has {preference_field}=False for campaign type {campaign_type.value}")
            return False
        logger.debug(f"[DEBUG] Rule 0 PASSED: Granular preference check passed for campaign type {campaign_type.value}")

        # Rule 1: Customer must have marketing consent
        email_opt_in = customer.get("email_opt_in", False)
        logger.debug(f"[DEBUG] Rule 1 - Marketing consent check: email_opt_in={email_opt_in}")
        if not email_opt_in:
            logger.debug(f"[DEBUG] Rule 1 FAILED: Customer does not have marketing consent")
            return False
        logger.debug(f"[DEBUG] Rule 1 PASSED: Customer has marketing consent")

        # Rule 2: For cart/checkout abandonment, check cart value threshold and inactivity
        if campaign_type in [CampaignType.CART_ABANDONMENT, CampaignType.CHECKOUT_ABANDONMENT]:
            logger.debug(f"[DEBUG] Rule 2 - Cart/checkout abandonment checks for {campaign_type.value}")
            
            # Extract cart value from event payload using PayloadNormalizer
            # This handles both webhook and storefront event formats
            # For storefront events without price data, fetches from Shopify API
            payload = trigger_event.get("payload", {})
            logger.debug(f"[DEBUG] Rule 2 - Payload keys: {list(payload.keys())}")
            
            # Get store credentials for API fallback
            store_domain = store.get("domain", "")
            store_access_token = store.get("access_token", "")
            
            # Try to get cart value from event first, then fall back to API
            cart_value = await PayloadNormalizer.get_cart_value_with_api_fallback(
                payload, store_domain, store_access_token
            )
            logger.debug(f"[DEBUG] Rule 2 - Cart value extracted: ${cart_value}")

            cart_value_minimum = getattr(settings, 'CART_VALUE_MINIMUM', 10)
            if cart_value > 0 and cart_value < cart_value_minimum:
                logger.debug(f"[DEBUG] Rule 2 FAILED: Cart value ${cart_value} below minimum threshold of ${cart_value_minimum}")
                return False
            elif cart_value == 0 and campaign_type == CampaignType.CHECKOUT_ABANDONMENT:
                logger.info(f"[DECISION] Cart value unavailable for checkout_abandonment, proceeding without minimum check")
            elif cart_value < cart_value_minimum:
                return False
            logger.debug(f"[DEBUG] Rule 2 - Cart value ${cart_value} meets minimum threshold")

            # Check if cart has been inactive for at least 1 hour
            # NOTE: This check is disabled for synchronous processing - 
            # The delayed scheduling is handled by campaign_scheduler.schedule_campaign()
            # which adds a configurable delay (default 1 hour for checkout_abandonment)
            logger.debug(f"[DEBUG] Rule 2 - Skipping inactivity check (handled by delayed scheduling)")
        else:
            logger.debug(f"[DEBUG] Rule 2 - Skipped: campaign_type is not cart/checkout abandonment")

        # Rule 3: For browse abandonment, check if customer has viewed at least 2 products
        if campaign_type == CampaignType.BROWSE_ABANDONMENT:
            logger.debug(f"[DEBUG] Rule 3 - Browse abandonment product view check")
            
            # Use product_view_sessions for accurate unique product count per session
            from app.services.product_view_tracker import product_view_tracker
            
            customer_id = context.get("customer", {}).get("id")
            store_id = context.get("store", {}).get("id")
            
            if customer_id and store_id:
                try:
                    product_count = await product_view_tracker.get_session_product_count(
                        UUID(customer_id), UUID(store_id)
                    )
                    logger.debug(f"[DEBUG] Rule 3 - Product count from sessions: {product_count}")
                    
                    product_view_minimum = getattr(settings, 'PRODUCT_VIEW_MINIMUM', 2)
                    if product_count < product_view_minimum:
                        logger.info(f"[DECISION] Rule 3 FAILED: {product_count} products viewed (minimum {product_view_minimum} required) for browse_abandonment")
                        return False
                    logger.info(f"[DECISION] Rule 3 PASSED: {product_count} products viewed for browse_abandonment")
                except Exception as e:
                    logger.error(f"[DEBUG] Rule 3 - Error checking product view count: {e}")
                    return False
            else:
                logger.warning(f"[DEBUG] Rule 3 - Missing customer_id or store_id")
                return False
        else:
            logger.debug(f"[DEBUG] Rule 3 - Skipped: campaign_type is not browse abandonment")

        # Rule 4: Don't send if customer has engaged with recent emails
        logger.debug(f"[DEBUG] Rule 4 - Email engagement check")
        email_engagement = behavioral.get("email_engagement", {})

        recent_opens = email_engagement.get("opens_7d", 0)
        recent_clicks = email_engagement.get("clicks_7d", 0)
        total_engagement = recent_opens + recent_clicks
        logger.debug(f"[DEBUG] Rule 4 - Email engagement: opens_7d={recent_opens}, clicks_7d={recent_clicks}, total={total_engagement}")

        # If customer is actively engaging with emails, don't send too many
        if total_engagement > 50:
            logger.debug(f"[DEBUG] Rule 4 FAILED: High email engagement ({total_engagement} > 50)")
            return False
        logger.debug(f"[DEBUG] Rule 4 PASSED: Email engagement {total_engagement} within limits")

        # Rule 5: Re-engagement specific rules
        if campaign_type == CampaignType.RE_ENGAGEMENT:
            logger.debug(f"[DEBUG] Rule 5 - Re-engagement specific rules")
            customer_id = customer.get("id")
            
            # Rule 5a: Customer must have made at least 1 purchase
            has_orders = await self._customer_has_orders(customer_id)
            logger.debug(f"[DEBUG] Rule 5a - Has orders check: has_orders={has_orders}")
            if not has_orders:
                logger.debug(f"[DEBUG] Rule 5a FAILED: Customer has no orders")
                return False
            logger.debug(f"[DEBUG] Rule 5a PASSED: Customer has orders")
            
            # Rule 5b: Days since last order > threshold (default 30)
            inactivity_threshold = getattr(settings, 'RE_ENGAGEMENT_INACTIVITY_DAYS', 30)
            days_since_last_order = customer.get("days_since_last_order", 0)
            logger.debug(f"[DEBUG] Rule 5b - Days since last order: days={days_since_last_order}, threshold={inactivity_threshold}")
            if days_since_last_order < inactivity_threshold:
                logger.debug(f"[DEBUG] Rule 5b FAILED: Days since last order < {inactivity_threshold}")
                return False
            logger.debug(f"[DEBUG] Rule 5b PASSED: Days since last order >= {inactivity_threshold}")
            
            # Rule 5c: No recent re-engagement emails (30-day cooldown)
            recent_re_engagement = await self._has_recent_re_engagement(customer_id)
            logger.debug(f"[DEBUG] Rule 5c - Recent re-engagement check: recent={recent_re_engagement}")
            if recent_re_engagement:
                logger.debug(f"[DEBUG] Rule 5c FAILED: Recent re-engagement exists")
                return False
            logger.debug(f"[DEBUG] Rule 5c PASSED: No recent re-engagement")
        else:
            logger.debug(f"[DEBUG] Rule 5 - Skipped: campaign_type is not re_engagement")

        logger.debug(f"[DEBUG] All business rules PASSED for campaign_type={campaign_type.value}")
        return True

    async def _customer_has_orders(self, customer_id: str) -> bool:
        """Check if customer has made at least 1 purchase"""
        try:
            from app.db import engine
            from sqlalchemy import text
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT EXISTS(
                            SELECT 1 FROM orders 
                            WHERE customer_id = :customer_id
                            LIMIT 1
                        )
                    """),
                    {"customer_id": str(customer_id)}
                )
                return result.scalar()
        except Exception as e:
            logger.error(f"Error checking customer orders: {e}")
            return False

    async def _has_recent_re_engagement(self, customer_id: str, days: int = None) -> bool:
        """Check if customer received re-engagement email in last N days"""
        if days is None:
            days = getattr(settings, 'RE_ENGAGEMENT_SUPPRESSION_DAYS', 30)
        try:
            from app.db import engine
            from sqlalchemy import text
            
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
            
            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT EXISTS(
                            SELECT 1 FROM messages 
                            WHERE customer_id = :customer_id
                            AND campaign_type = 're_engagement'
                            AND sent_at > :cutoff_date
                            LIMIT 1
                        )
                    """),
                    {
                        "customer_id": str(customer_id),
                        "cutoff_date": cutoff_date
                    }
                )
                return result.scalar()
        except Exception as e:
            logger.error(f"Error checking recent re-engagement: {e}")
            return False

    async def _check_higher_priority_pending(
        self,
        customer_id: Optional[str],
        store_id: Optional[str],
        new_campaign_type: str
    ) -> Dict[str, Any]:
        """
        Check if there's a higher priority pending campaign.
        If yes, the new campaign should not be created (Strategy A).

        Campaign Priority (higher = more important):
        - post_purchase: 5 (independent lifecycle, cancels all abandonment)
        - checkout_abandonment: 4
        - cart_abandonment: 3
        - browse_abandonment: 2
        - re_engagement: 5 (independent lifecycle)

        Campaigns with independent lifecycles (post_purchase, re_engagement)
        are never blocked by abandonment campaigns because:
        - post_purchase: customer already purchased, abandonment is irrelevant;
          superseding will cancel the pending abandonment campaigns
        - re_engagement: triggered by time-based inactivity, not the purchase funnel
        """
        if not customer_id or not store_id or not new_campaign_type:
            return {"should_create": True, "reason": "Missing parameters for priority check"}

        INDEPENDENT_CAMPAIGNS = {"post_purchase", "re_engagement"}
        if new_campaign_type in INDEPENDENT_CAMPAIGNS:
            return {"should_create": True, "reason": f"{new_campaign_type} has independent lifecycle"}

        CAMPAIGN_PRIORITY = {
            "post_purchase": 5,
            "re_engagement": 5,
            "checkout_abandonment": 4,
            "cart_abandonment": 3,
            "browse_abandonment": 2,
        }

        new_priority = CAMPAIGN_PRIORITY.get(new_campaign_type, 0)

        try:
            from app.db import engine
            from sqlalchemy import text

            with engine.connect() as conn:
                result = conn.execute(
                    text("""
                        SELECT campaign_type
                        FROM campaign_execution
                        WHERE customer_id = :customer_id
                        AND store_id = :store_id
                        AND status = 'pending'
                    """),
                    {
                        "customer_id": str(customer_id),
                        "store_id": str(store_id)
                    }
                )

                for row in result:
                    existing_type = row[0]
                    existing_priority = CAMPAIGN_PRIORITY.get(existing_type, 0)
                    if existing_priority > new_priority:
                        logger.info(
                            f"Higher priority campaign pending: {existing_type} "
                            f"(priority {existing_priority} > {new_priority})"
                        )
                        return {
                            "should_create": False,
                            "reason": f"Higher priority campaign pending: {existing_type}"
                        }
        except Exception as e:
            logger.error(f"Error checking pending campaigns: {e}")
            # Fail open - allow creation if check fails

        return {"should_create": True, "reason": "No higher priority campaigns pending"}

    async def _get_learning_recommendations(self, store_id: UUID, campaign_type: CampaignType) -> Dict[str, Any]:
        """Get learning loop recommendations for optimization."""
        from app.services.learning_loop_service import LearningLoopService
        
        cache_key = f"{store_id}_{campaign_type.value}"
        
        # Check cache (refresh every hour)
        if cache_key in self.learning_cache:
            cached_time, cached_data = self.learning_cache[cache_key]
            if datetime.utcnow() - cached_time < timedelta(hours=1):
                return cached_data
        
        try:
            # Get best performing content
            best_content = await LearningLoopService.get_best_performing_content(
                store_id, campaign_type.value, days=30
            )
            
            # Get optimal send times
            optimal_times = await LearningLoopService.get_optimal_send_times(
                store_id, days=30
            )
            
            recommendations = {
                "best_templates": best_content[:3] if best_content else [],
                "recommended_hours": optimal_times.get("recommended_hours", [10, 14, 16]),
                "best_hour": optimal_times.get("best_performing_hour", {}).get("hour", 10)
            }
            
            # Cache the results
            self.learning_cache[cache_key] = (datetime.utcnow(), recommendations)
            
            return recommendations
        except Exception as e:
            # If learning loop fails, return defaults
            return {
                "best_templates": [],
                "recommended_hours": [10, 14, 16],
                "best_hour": 10
            }
    
    def _get_optimal_send_time(self, recommendations: Dict[str, Any]) -> datetime:
        """Calculate optimal send time based on learning loop data."""
        from datetime import timezone
        best_hour = recommendations.get("best_hour", 10)
        recommended_hours = recommendations.get("recommended_hours", [10, 14, 16])

        now = datetime.now(timezone.utc)

        # Try to schedule at the best performing hour
        for hour in recommended_hours:
            scheduled_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
            if scheduled_time > now:
                # This hour is in the future today
                return scheduled_time

        # If all recommended hours passed, schedule for tomorrow at best hour
        tomorrow = now + timedelta(days=1)
        return tomorrow.replace(hour=best_hour, minute=0, second=0, microsecond=0)
    
    async def _create_send_decision(self, context: Dict, campaign_type: CampaignType) -> Dict:
        """Create a send decision with learning loop optimization"""
        store_id = context.get("store", {}).get("id")
        
        # Get learning-based recommendations
        recommendations = {}
        if store_id:
            try:
                recommendations = await self._get_learning_recommendations(
                    UUID(store_id), campaign_type
                )
            except:
                pass
        
        scheduled_at = self._get_campaign_aware_send_time(campaign_type, recommendations)
        
        return {
            "decision_type": DecisionType.SEND.value,
            "campaign_type": campaign_type.value,
            "channel": "email",
            "scheduled_at": scheduled_at,
            "decision_reason": self._generate_decision_reason(context, campaign_type, recommendations),
            "learning_recommendations": recommendations,
            "context_snapshot": {
                "customer_id": context.get("customer", {}).get("id"),
                "trigger_event": context.get("trigger_event", {}).get("event_type"),
                "timestamp": context.get("timestamp")
            }
        }
    
    def _get_campaign_aware_send_time(self, campaign_type: CampaignType, recommendations: Dict[str, Any]) -> datetime:
        """Calculate send time respecting campaign-type-specific delays + optimal hour.
        
        For campaigns with multi-day delays (post_purchase, re_engagement):
          - Base time = now + configured delay
          - Apply optimal hour on the target day
        
        For campaigns with short delays (cart/checkout/browse abandonment):
          - Use configured delay directly (time-sensitive, don't wait for optimal hour)
        
        For other campaigns:
          - Fall back to _get_optimal_send_time()
        """
        from datetime import timezone

        now = datetime.now(timezone.utc)
        best_hour = recommendations.get("best_hour", 10)

        if campaign_type == CampaignType.POST_PURCHASE:
            delay_days = getattr(settings, 'POST_PURCHASE_DELAY_DAYS', 1)
            delay_hours = getattr(settings, 'POST_PURCHASE_DELAY_HOURS', 0)
            delay_minutes = getattr(settings, 'POST_PURCHASE_DELAY_MINUTES', 0)
            total_delay = timedelta(days=delay_days, hours=delay_hours, minutes=delay_minutes)
            if not getattr(settings, 'CAMPAIGN_OPTIMAL_HOUR_ALIGNMENT_ENABLED', True):
                return now + total_delay
            base_time = now + total_delay
            candidate = base_time.replace(hour=best_hour, minute=0, second=0, microsecond=0)
            if candidate < base_time:
                candidate += timedelta(days=1)
            return candidate

        elif campaign_type == CampaignType.RE_ENGAGEMENT:
            delay_days = getattr(settings, 'RE_ENGAGEMENT_DELAY_DAYS', 0)
            delay_hours = getattr(settings, 'RE_ENGAGEMENT_DELAY_HOURS', 0)
            delay_minutes = getattr(settings, 'RE_ENGAGEMENT_DELAY_MINUTES', 0)
            total_delay = timedelta(days=delay_days, hours=delay_hours, minutes=delay_minutes)
            if not getattr(settings, 'CAMPAIGN_OPTIMAL_HOUR_ALIGNMENT_ENABLED', True):
                return now + total_delay
            base_time = now + total_delay
            candidate = base_time.replace(hour=best_hour, minute=0, second=0, microsecond=0)
            if candidate < base_time:
                candidate += timedelta(days=1)
            return candidate

        elif campaign_type in (CampaignType.CART_ABANDONMENT, CampaignType.CHECKOUT_ABANDONMENT):
            if campaign_type == CampaignType.CART_ABANDONMENT:
                delay_days = getattr(settings, 'CART_ABANDONMENT_DELAY_DAYS', 0)
                delay_hours = getattr(settings, 'CART_ABANDONMENT_DELAY_HOURS', 1)
                delay_minutes = getattr(settings, 'CART_ABANDONMENT_DELAY_MINUTES', 0)
            else:
                delay_days = getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_DAYS', 0)
                delay_hours = getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_HOURS', 0)
                delay_minutes = getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_MINUTES', 1)
            total_delay = timedelta(days=delay_days, hours=delay_hours, minutes=delay_minutes)
            return now + total_delay

        elif campaign_type == CampaignType.BROWSE_ABANDONMENT:
            delay_days = getattr(settings, 'BROWSE_ABANDONMENT_DELAY_DAYS', 0)
            delay_hours = getattr(settings, 'BROWSE_ABANDONMENT_DELAY_HOURS', 4)
            delay_minutes = getattr(settings, 'BROWSE_ABANDONMENT_DELAY_MINUTES', 0)
            total_delay = timedelta(days=delay_days, hours=delay_hours, minutes=delay_minutes)
            return now + total_delay

        else:
            return self._get_optimal_send_time(recommendations)
    
    def _create_skip_decision(self, context: Dict, campaign_type: CampaignType, reason: str) -> Dict:
        """Create a skip decision"""
        return {
            "decision_type": DecisionType.SKIP.value,
            "campaign_type": campaign_type.value,
            "channel": "email",
            "scheduled_at": None,
            "decision_reason": f"SKIP: {reason}",
            "context_snapshot": {
                "customer_id": context.get("customer", {}).get("id"),
                "trigger_event": context.get("trigger_event", {}).get("event_type"),
                "timestamp": context.get("timestamp")
            }
        }
    
    def _generate_decision_reason(self, context: Dict, campaign_type: CampaignType, recommendations: Dict = None) -> str:
        """Generate explainable decision reason with learning insights"""
        trigger_event = context.get("trigger_event", {})
        customer = context.get("customer", {})
        
        reasons = []
        
        if campaign_type == CampaignType.CART_ABANDONMENT:
            reasons.append("Detected cart abandonment based on add_to_cart followed by no purchase")
        elif campaign_type == CampaignType.CHECKOUT_ABANDONMENT:
            reasons.append("Detected checkout abandonment based on checkout_started followed by no purchase")
        elif campaign_type == CampaignType.BROWSE_ABANDONMENT:
            reasons.append("Detected browse abandonment based on product view without purchase")
        elif campaign_type == CampaignType.POST_PURCHASE:
            reasons.append("Post-purchase follow-up triggered")
        elif campaign_type == CampaignType.RE_ENGAGEMENT:
            reasons.append("Customer re-engagement opportunity detected")
        
        reasons.append(f"Customer {customer.get('first_name', 'Unknown')} has marketing consent")
        
        # Add learning loop insights
        if recommendations:
            best_hour = recommendations.get("best_hour")
            if best_hour:
                if campaign_type in (CampaignType.POST_PURCHASE, CampaignType.RE_ENGAGEMENT):
                    reasons.append(f"Scheduled at optimal time based on {best_hour}:00 historical performance")
                else:
                    reasons.append(f"Learning insight: best historical send hour is {best_hour}:00 (using fixed delay instead)")
            
            best_templates = recommendations.get("best_templates", [])
            if best_templates and len(best_templates) > 0:
                top_template = best_templates[0]
                reasons.append(f"Using high-performing content template: {top_template.get('template_name', 'optimized')}")
        
        return "; ".join(reasons)