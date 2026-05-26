from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import asyncio
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)


def normalize_boolean(value: Any) -> bool:
    """
    Normalize a value to a boolean.
    
    Handles various input types that might come from Shopify webhooks:
    - Boolean True/False -> returns as-is
    - String "true" / "True" / "TRUE" -> True
    - String "false" / "False" / "FALSE" -> False
    - String "1" -> True
    - String "0" -> False
    - None -> False
    - Any other value -> bool(value)
    
    Args:
        value: Any value that might represent a boolean
        
    Returns:
        bool: Normalized boolean value
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ('true', '1', 'yes', 'on')
    if value is None:
        return False
    return bool(value)

class PreSendValidator:
    CAMPAIGN_PREFERENCE_MAP = {
        "cart_abandonment": "cart_abandonment",
        "checkout_abandonment": "cart_abandonment",
        "browse_abandonment": "browse_abandonment",
        "post_purchase": "post_purchase",
        "re_engagement": "repeat_purchase",
    }

    """Pre-send validation to prevent embarrassing mistakes and ensure safe automation"""
    
    def __init__(self, db_service):
        self.db = db_service
    
    async def validate(self, decision_id: str) -> Dict[str, Any]:
        """
        Pre-send safety gate check before triggering an action
        Maps directly to your _pre_send_safety_gate specification
        """
        logger.info(f"[PreSendValidator] Starting validation for decision_id: {decision_id}")
        
        # Get the original decision
        decision = await self.db.get_ai_decision(decision_id)
        if not decision:
            logger.error(f"[PreSendValidator] Decision {decision_id} not found")
            return {
                "approved": False,
                "reason_code": "DECISION_NOT_FOUND",
                "reason": "Original decision record not found"
            }
        logger.info(f"[PreSendValidator] Found decision: {decision.get('decision_type')} - {decision.get('campaign_type')}")
        
        # Get the context for re-validation
        context_wrapper = await self.db.get_ai_context(decision["context_id"])
        if not context_wrapper:
            logger.error(f"[PreSendValidator] Context not found for decision {decision_id}")
            return {
                "approved": False,
                "reason_code": "CONTEXT_NOT_FOUND", 
                "reason": "Decision context not found"
            }
        logger.info(f"[PreSendValidator] Found context wrapper with keys: {list(context_wrapper.keys())}")
        
        # Extract the actual context from the context_payload
        context = context_wrapper.get("context_payload", {})
        if not context:
            logger.error(f"[PreSendValidator] Context payload is empty for decision {decision_id}")
            return {
                "approved": False,
                "reason_code": "CONTEXT_PAYLOAD_EMPTY", 
                "reason": "Decision context payload is empty"
            }
        logger.info(f"[PreSendValidator] Context payload keys: {list(context.keys())}")
        
        # Safety Gate Check 1: Unsubscribed Customers
        logger.info(f"[PreSendValidator] Running Check 1: Customer Opt-In")
        customer_validation = await self._validate_customer_opt_in(context)
        logger.info(f"[PreSendValidator] Check 1 result: approved={customer_validation['approved']}, reason={customer_validation.get('reason_code')}")
        if not customer_validation["approved"]:
            return customer_validation
        
        # Safety Gate Check 1b: Granular Email Preferences
        logger.info(f"[PreSendValidator] Running Check 1b: Granular Email Preferences")
        preference_validation = await self._validate_email_preferences(context, decision)
        logger.info(f"[PreSendValidator] Check 1b result: approved={preference_validation['approved']}, reason={preference_validation.get('reason_code')}")
        if not preference_validation["approved"]:
            return preference_validation
        
        # Safety Gate Check 2: Frequency Limits (24h and 7d)
        logger.info(f"[PreSendValidator] Running Check 2: Frequency Limits")
        fatigue_validation = await self._validate_frequency_limits(context)
        logger.info(f"[PreSendValidator] Check 2 result: approved={fatigue_validation['approved']}, reason={fatigue_validation.get('reason_code')}")
        if not fatigue_validation["approved"]:
            return fatigue_validation
        
        # Safety Gate Check 3: Cooldown Period
        logger.info(f"[PreSendValidator] Running Check 3: Cooldown Period")
        cooldown_validation = await self._validate_cooldown_period(context, decision)
        logger.info(f"[PreSendValidator] Check 3 result: approved={cooldown_validation['approved']}, reason={cooldown_validation.get('reason_code')}")
        if not cooldown_validation["approved"]:
            return cooldown_validation
        
        # Safety Gate Check 4: Store AI Status
        logger.info(f"[PreSendValidator] Running Check 4: Store AI Status")
        store_validation = await self._validate_store_status(context)
        logger.info(f"[PreSendValidator] Check 4 result: approved={store_validation['approved']}, reason={store_validation.get('reason_code')}")
        if not store_validation["approved"]:
            return store_validation
        
        # Additional safety checks from original implementation
        logger.info(f"[PreSendValidator] Running Check 5: Conflict Check")
        conflict_validation = await self._check_for_conflicts(decision, context)
        logger.info(f"[PreSendValidator] Check 5 result: approved={conflict_validation['approved']}, reason={conflict_validation.get('reason_code')}")
        if not conflict_validation["approved"]:
            return conflict_validation
        
        logger.info(f"[PreSendValidator] All checks passed for decision {decision_id}")
        return {
            "approved": True,
            "reason_code": "ALL_SAFETY_CHECKS_PASSED",
            "reason": "All pre-send safety gate checks passed"
        }
    
    async def _validate_customer_opt_in(self, context: Dict) -> Dict[str, Any]:
        """Safety Gate Check 1: Unsubscribed Customers
        Check the marketing_opt_in flag from the event payload first, then fall back to database.
        If the customer has opted out, no email will be sent.
        
        Note: buyer_accepts_marketing at checkout level is an opt-IN signal only.
        A false value means no new consent was given at checkout, NOT that the customer opted out.
        Only customer.accepts_marketing = false or database email_opt_in = false indicates opt-out."""
        
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        
        if not customer_id or not store_id:
            return {
                "approved": False,
                "reason_code": "MISSING_CUSTOMER_INFO",
                "reason": "Missing customer or store information"
            }
        
        # First, check the event payload for accepts_marketing (from Shopify webhook)
        # This is more up-to-date than the database
        # The payload is in trigger_event.payload (from context_assembler)
        trigger_event = context.get("trigger_event", {})
        logger.info(f"[PreSendValidator] trigger_event type: {type(trigger_event)}, keys: {list(trigger_event.keys()) if isinstance(trigger_event, dict) else 'N/A'}")
        
        event_payload = trigger_event.get("payload", {}) if isinstance(trigger_event, dict) else getattr(trigger_event, 'payload', {})
        logger.info(f"[PreSendValidator] event_payload type: {type(event_payload)}, keys: {list(event_payload.keys()) if isinstance(event_payload, dict) else 'N/A'}")
        
        customer_payload = event_payload.get("customer", {}) if isinstance(event_payload, dict) else {}
        logger.info(f"[PreSendValidator] customer_payload type: {type(customer_payload)}, keys: {list(customer_payload.keys()) if isinstance(customer_payload, dict) else 'N/A'}")
        
        # Check accepts_marketing from event payload (Shopify field)
        if "accepts_marketing" in customer_payload:
            accepts_marketing = normalize_boolean(customer_payload.get("accepts_marketing", False))
            logger.info(f"[PreSendValidator] accepts_marketing: {accepts_marketing}")
            if not accepts_marketing:
                logger.info(f"Safety Gate: Customer {customer_id} is unsubscribed (from event payload).")
                return {
                    "approved": False,
                    "reason_code": "OPTED_OUT",
                    "reason": "Customer has unsubscribed from marketing"
                }
            logger.info(f"[PreSendValidator] Customer {customer_id} accepts marketing (from event payload).")
            return {"approved": True, "reason_code": "CUSTOMER_OPTED_IN"}
        
        # Also check buyer_accepts_marketing at checkout level
        # Note: buyer_accepts_marketing is an opt-IN signal only.
        # true = customer consented at checkout → approve
        # false = customer didn't check the marketing box → NOT an opt-out, fall through to DB
        if "buyer_accepts_marketing" in event_payload:
            buyer_accepts_marketing = normalize_boolean(event_payload.get("buyer_accepts_marketing", False))
            logger.info(f"[PreSendValidator] buyer_accepts_marketing: {buyer_accepts_marketing}")
            if buyer_accepts_marketing:
                logger.info(f"[PreSendValidator] Customer {customer_id} accepts marketing (from buyer_accepts_marketing).")
                return {"approved": True, "reason_code": "CUSTOMER_OPTED_IN"}
            logger.info(f"[PreSendValidator] buyer_accepts_marketing is false for {customer_id} — not an opt-out, falling through to database check")
        
        logger.info(f"[PreSendValidator] No accepts_marketing in event payload, falling back to database")
        # Fall back to database check if event payload doesn't have marketing info
        customer = await self.db.get_customer(customer_id)
        if not customer:
            return {
                "approved": False,
                "reason_code": "CUSTOMER_NOT_FOUND",
                "reason": "Customer record no longer exists"
            }
        
        # Check if customer is unsubscribed from database
        if not customer.email_opt_in:
            logger.info(f"Safety Gate: Customer {customer.id} is unsubscribed (from database).")
            return {
                "approved": False,
                "reason_code": "OPTED_OUT",
                "reason": "Customer has unsubscribed from marketing"
            }
        
        return {"approved": True, "reason_code": "CUSTOMER_OPTED_IN"}
    
    async def _validate_email_preferences(self, context: Dict, decision: Dict) -> Dict[str, Any]:
        """Safety Gate Check 1b: Granular Email Preferences
        Check the EmailPreference record for the specific campaign type.
        If the customer has opted out of this campaign type, block the email."""
        
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        campaign_type = decision.get("campaign_type")
        
        if not customer_id or not store_id:
            return {"approved": True, "reason_code": "MISSING_IDS_SKIP_CHECK"}
        
        try:
            from app.db import engine as _engine
            from sqlalchemy import text
            import asyncio
            
            def _get_preferences():
                with _engine.connect() as conn:
                    result = conn.execute(
                        text("""
                            SELECT cart_abandonment, browse_abandonment, post_purchase,
                                   repeat_purchase, marketing, all_marketing
                            FROM email_preferences
                            WHERE customer_id = :customer_id AND store_id = :store_id
                        """),
                        {"customer_id": str(customer_id), "store_id": str(store_id)}
                    )
                    return result.fetchone()
            
            row = await asyncio.to_thread(_get_preferences)
            
            if not row:
                logger.info(f"[PreSendValidator] No EmailPreference record found for customer {customer_id}, allowing send")
                return {"approved": True, "reason_code": "NO_PREFERENCE_RECORD"}
            
            preference_field = self.CAMPAIGN_PREFERENCE_MAP.get(campaign_type)
            if preference_field:
                field_index = {
                    "cart_abandonment": 0,
                    "browse_abandonment": 1,
                    "post_purchase": 2,
                    "repeat_purchase": 3,
                    "marketing": 4,
                }.get(preference_field)
                
                if field_index is not None:
                    preference_value = row[field_index] if row[field_index] is not None else True
                    if not preference_value:
                        logger.info(f"Safety Gate: Customer {customer_id} has {preference_field}=False, blocking campaign {campaign_type}")
                        return {
                            "approved": False,
                            "reason_code": "OPTED_OUT_CAMPAIGN_TYPE",
                            "reason": f"Customer has opted out of {preference_field} emails"
                        }
            
            logger.info(f"[PreSendValidator] Granular preference check passed for customer {customer_id}, campaign {campaign_type}")
            return {"approved": True, "reason_code": "PREFERENCE_CHECK_PASSED"}
            
        except Exception as e:
            logger.warning(f"[PreSendValidator] Failed to check email preferences: {e}. Allowing send (fail-open).")
            return {"approved": True, "reason_code": "PREFERENCE_CHECK_FAILED_OPEN"}
    
    async def _validate_frequency_limits(self, context: Dict) -> Dict[str, Any]:
        """Safety Gate Check 2: Frequency Limits
        Check if customer has exceeded store-configured message caps.
        Default: 1 message per 24 hours and 3 messages per 7 days.
        The fatigue object tracks messages sent in the last 24 hours and 7 days."""

        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        store = context.get("store", {})

        if not customer_id or not store_id:
            return {
                "approved": False,
                "reason_code": "MISSING_CONTEXT",
                "reason": "Missing customer or store context"
            }

        frequency_caps = store.get("frequency_caps", {}) if store else {}
        daily_cap_raw = frequency_caps.get("daily", settings.DEFAULT_FREQUENCY_CAPS_DAILY)
        weekly_cap_raw = frequency_caps.get("weekly", settings.DEFAULT_FREQUENCY_CAPS_WEEKLY)
        daily_cap = int(daily_cap_raw) if daily_cap_raw is not None else settings.DEFAULT_FREQUENCY_CAPS_DAILY
        weekly_cap = int(weekly_cap_raw) if weekly_cap_raw is not None else settings.DEFAULT_FREQUENCY_CAPS_WEEKLY

        # Get current fatigue state - computed from messages table
        from datetime import datetime, timezone, timedelta
        from sqlalchemy import text
        from app.db import engine as _engine

        def _get_fatigue():
            with _engine.connect() as conn:
                now = datetime.now(timezone.utc)
                time_24h_ago = now - timedelta(hours=24)
                time_7d_ago = now - timedelta(days=7)

                result_24h = conn.execute(
                    text("""
                        SELECT COUNT(*) FROM messages
                        WHERE store_id = :store_id AND customer_id = :customer_id
                        AND sent_at >= :time_24h_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_24h_ago": time_24h_ago}
                )
                messages_24h = result_24h.scalar() or 0

                result_7d = conn.execute(
                    text("""
                        SELECT COUNT(*) FROM messages
                        WHERE store_id = :store_id AND customer_id = :customer_id
                        AND sent_at >= :time_7d_ago
                        AND status IN ('sent', 'delivered', 'opened', 'clicked')
                    """),
                    {"store_id": str(store_id), "customer_id": str(customer_id), "time_7d_ago": time_7d_ago}
                )
                messages_7d = result_7d.scalar() or 0

                return messages_24h, messages_7d

        import asyncio
        messages_24h, messages_7d = await asyncio.to_thread(_get_fatigue)

        # Check 24-hour limit (store-configured daily cap)
        if messages_24h >= daily_cap:
            logger.info(f"Safety Gate: Customer {customer_id} exceeded 24-hour limit ({daily_cap}).")
            return {
                "approved": False,
                "reason_code": "FATIGUE_24H_LIMIT",
                "reason": f"Customer exceeded 24-hour message limit ({daily_cap})"
            }

        # Check 7-day limit (store-configured weekly cap)
        if messages_7d >= weekly_cap:
            logger.info(f"Safety Gate: Customer {customer_id} exceeded 7-day limit ({weekly_cap}).")
            return {
                "approved": False,
                "reason_code": "FATIGUE_7D_LIMIT",
                "reason": f"Customer exceeded 7-day message limit ({weekly_cap})"
            }

        return {"approved": True, "reason_code": "FREQUENCY_LIMITS_VALID"}
    
    async def _validate_cooldown_period(self, context: Dict, decision: Dict) -> Dict[str, Any]:
        """Safety Gate Check 3: Cooldown Period
        After a purchase, customer enters cooldown period.
        Prevent additional messages in immediate aftermath of purchase.
        Ensure re-engagement doesn't occur too soon."""
        
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        
        if not customer_id or not store_id:
            return {
                "approved": False,
                "reason_code": "MISSING_CONTEXT",
                "reason": "Missing customer or store context"
            }
        
        # Get customer journey state to check cooldown
        journey_state = await self.db.get_customer_journey_state(customer_id, store_id)
        
        if not journey_state:
            return {"approved": True, "reason_code": "NO_JOURNEY_STATE"}  # No cooldown if no state
        
        # YOUR SPEC: Check if in cooldown period
        current_state = journey_state.get("current_state")
        if current_state == "cooldown":
            from datetime import datetime
            from app.core.config import settings
            entered_at = datetime.fromisoformat(journey_state["entered_at"])
            days_in_cooldown = (datetime.utcnow() - entered_at).days
            
            cooldown_days = getattr(settings, 'COOLDOWN_PERIOD_DAYS', 7)
            if days_in_cooldown < cooldown_days:
                print(f"Safety Gate: Customer {customer_id} is still in cooldown ({days_in_cooldown} days).")
                return {
                    "approved": False,
                    "reason_code": "COOLDOWN_PERIOD_ACTIVE",
                    "reason": f"Customer in cooldown period ({days_in_cooldown}/{cooldown_days} days)"
                }
        
        return {"approved": True, "reason_code": "COOLDOWN_CHECK_PASSED"}
    
    async def _check_for_conflicts(self, decision: Dict, context: Dict) -> Dict[str, Any]:
        """Check for newer decisions that might conflict with this one"""
        
        customer_id = context.get("customer", {}).get("id")
        store_id = context.get("store", {}).get("id")
        decision_created_at = decision.get("created_at")
        
        if not all([customer_id, store_id, decision_created_at]):
            return {
                "approved": False,
                "reason_code": "MISSING_IDENTIFIERS",
                "reason": "Missing required identifiers for conflict check"
            }
        
        # Check for newer decisions that might conflict with this one
        try:
            newer_decisions = await self.db.get_newer_decisions(customer_id, store_id, decision_created_at)
            
            if newer_decisions:
                return {
                    "approved": False,
                    "reason_code": "CONFLICTING_DECISIONS_EXIST",
                    "reason": f"Found {len(newer_decisions)} newer decisions that may conflict with this one"
                }
        except Exception as e:
            logger.warning(f"Conflict checking failed for decision {decision.get('id')}: {str(e)}. Proceeding with validation.")
        
        return {"approved": True, "reason_code": "NO_CONFLICTS_DETECTED"}
    
    async def _validate_store_status(self, context: Dict) -> Dict[str, Any]:
        """Validate store AI is still active and store is not paused"""
        
        from app.services.platform_safety_service import PlatformSafetyService
        if await PlatformSafetyService.is_system_paused():
            return {
                "approved": False,
                "reason_code": "SYSTEM_PAUSED",
                "reason": "Platform is paused - all campaign processing halted"
            }

        store_id = context.get("store", {}).get("id")
        if not store_id:
            return {
                "approved": False,
                "reason_code": "MISSING_STORE_ID",
                "reason": "Store identifier missing from context"
            }
        
        store = await self.db.get_store(store_id)
        if not store:
            return {
                "approved": False,
                "reason_code": "STORE_NOT_FOUND",
                "reason": "Store record not found"
            }
        
        # Check if store is paused at admin request (user preference)
        if store.paused:
            return {
                "approved": False,
                "reason_code": "STORE_PAUSED",
                "reason": "Store has been paused by admin"
            }
        
        # Check store AI status
        if store.status != "active":
            return {
                "approved": False,
                "reason_code": "STORE_AI_PAUSED",
                "reason": "Store AI has been paused"
            }
        
        # Check subscription status (billing state)
        subscription = await self.db.get_subscription_by_store(store_id)
        if subscription and subscription.status != "active":
            return {
                "approved": False,
                "reason_code": "SUBSCRIPTION_INACTIVE",
                "reason": f"Subscription is {subscription.status}"
            }
        
        return {"approved": True, "reason_code": "STORE_VALID"}
    
    def _decision_supersedes(self, older_decision: Dict, newer_decision: Dict) -> bool:
        """Determine if newer decision supersedes older one"""
        
        older_campaign = older_decision.get("campaign_type")
        newer_campaign = newer_decision.get("campaign_type")
        
        # Priority order (higher priority campaigns supersede lower ones)
        campaign_priority = {
            "purchase_completed": 5,    # Highest priority - cancels everything
            "post_purchase": 4,         # High priority
            "cart_abandonment": 3,      # Medium-high priority
            "browse_abandonment": 2,    # Medium priority  
            "re_engagement": 1,         # Lower priority
            "general": 0                # Lowest priority
        }
        
        older_priority = campaign_priority.get(older_campaign, 0)
        newer_priority = campaign_priority.get(newer_campaign, 0)
        
        # Newer decision supersedes if it has equal or higher priority
        return newer_priority >= older_priority
    
    async def _get_recent_purchases(self, customer_id: str, store_id: str, hours: int = 2) -> list:
        """Get purchases made since decision was created"""
        since_time = datetime.utcnow() - timedelta(hours=hours)
        return await self.db.get_customer_orders_after_time(customer_id, store_id, since_time)