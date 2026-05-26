from enum import Enum
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from uuid import UUID
import asyncio
import logging

from app.services.product_view_tracker import product_view_tracker
from app.services.abandonment_campaign_metrics import abandonment_campaign_metrics
# Note: cart_activity_tracker removed - superseding handles freshness now

logger = logging.getLogger(__name__)


# =========================================================
# ENUMS
# =========================================================

class CustomerJourneyState(Enum):
    UNKNOWN = "unknown"
    BROWSING = "browsing"
    CART_ACTIVE = "cart_active"
    CHECKOUT_ACTIVE = "checkout_active"
    PURCHASED = "purchased"
    COOLDOWN = "cooldown"
    RE_ENGAGED = "re_engaged"


class StateTransitionReason(Enum):
    PRODUCT_VIEW = "product_view"
    ADD_TO_CART = "add_to_cart"
    CHECKOUT_STARTED = "checkout_started"
    CHECKOUT_UPDATED = "checkout_updated"
    PURCHASE_COMPLETED = "purchase_completed"
    EMAIL_OPENED = "email_opened"
    EMAIL_CLICKED = "email_clicked"
    TIME_EXPIRED = "time_expired"
    MANUAL_RESET = "manual_reset"


# =========================================================
# CUSTOMER STATE MANAGER
# =========================================================

class CustomerStateManager:
    _customer_locks: Dict[str, asyncio.Lock] = {}

    def __init__(self, db_service):
        self.db = db_service
        self.state_ttl = {
            CustomerJourneyState.BROWSING: timedelta(hours=2),
            CustomerJourneyState.CART_ACTIVE: timedelta(hours=24),
            CustomerJourneyState.CHECKOUT_ACTIVE: timedelta(hours=2),
            CustomerJourneyState.PURCHASED: timedelta(days=30),
            CustomerJourneyState.COOLDOWN: timedelta(days=7),
            CustomerJourneyState.RE_ENGAGED: timedelta(days=14)
        }

    def _get_customer_lock(self, customer_id: str, store_id: str) -> asyncio.Lock:
        lock_key = f"{customer_id}:{store_id}"
        if lock_key not in CustomerStateManager._customer_locks:
            CustomerStateManager._customer_locks[lock_key] = asyncio.Lock()
        return CustomerStateManager._customer_locks[lock_key]

    async def get_current_state(self, customer_id: str, store_id: str) -> Dict[str, Any]:
        persisted_state = await self.db.get_customer_journey_state(customer_id, store_id)

        if persisted_state and not self._is_state_expired(persisted_state):
            return persisted_state

        now = datetime.now(timezone.utc).isoformat()
        new_state = {
            "customer_id": customer_id,
            "store_id": store_id,
            "current_state": CustomerJourneyState.BROWSING.value,
            "previous_state": None,
            "transition_reason": StateTransitionReason.TIME_EXPIRED.value,
            "entered_at": now,
            "updated_at": now
        }
        await self.db.create_customer_journey_state(new_state)
        return new_state

    async def process_event_transition(self, customer_id: str, store_id: str,
                                       event_type: str, event_data: Dict) -> Optional[Dict[str, Any]]:
        lock = self._get_customer_lock(customer_id, store_id)
        async with lock:
            return await self._process_event_transition_inner(customer_id, store_id, event_type, event_data)

    async def _process_event_transition_inner(self, customer_id: str, store_id: str,
                                               event_type: str, event_data: Dict) -> Optional[Dict[str, Any]]:

        current_state = await self.get_current_state(customer_id, store_id)

        try:
            current_enum = CustomerJourneyState(current_state["current_state"])
        except Exception:
            current_enum = CustomerJourneyState.UNKNOWN

        next_info = self._determine_next_state(current_enum, event_type)
        if not next_info:
            return None

        next_state, reason = next_info
        if next_state == current_enum and event_type not in ("purchase_completed", "checkout_updated"):
            return None

        # Note: Campaign cancellation is handled by event processor's _handle_campaign_superseding()
        # The event processor calls campaign_supersede_service.handle_event_superseding() on every event
        # No need to duplicate that logic here - state machine focuses on state transitions only

        # Clear sessions based on state transition
        await self._clear_sessions_on_transition(customer_id, store_id, next_state)

        now = datetime.now(timezone.utc).isoformat()
        update = {
            "customer_id": customer_id,
            "store_id": store_id,
            "current_state": next_state.value,
            "previous_state": current_state["current_state"],
            "transition_reason": reason.value,
            "entered_at": now,
            "updated_at": now
        }
        await self.db.update_customer_journey_state(update)
        return update

    async def _clear_sessions_on_transition(self, customer_id: str, store_id: str,
                                           next_state: CustomerJourneyState):
        """Clear product view and cart activity sessions based on state transition"""
        try:
            customer_uuid = UUID(customer_id)
            store_uuid = UUID(store_id)

            if next_state == CustomerJourneyState.CART_ACTIVE:
                # When transitioning to CART_ACTIVE, clear product view session (browse abandonment cancelled)
                result = await product_view_tracker.clear_session(customer_uuid, store_uuid)
                logger.info(
                    f"Browse abandonment cancelled: customer_id={customer_id}, store_id={store_id}, "
                    f"reason=transition_to_cart_active, products_viewed={result.get('products_viewed', 0)}"
                )

            elif next_state in (CustomerJourneyState.CHECKOUT_ACTIVE, CustomerJourneyState.PURCHASED):
                # Note: cart_activity.clear_activity removed - superseding handles cancellation
                # The campaign_supersede_service cancels pending campaigns on checkout/purchase events
                logger.info(
                    f"Cart abandonment will be cancelled by superseding: customer_id={customer_id}, "
                    f"store_id={store_id}, reason=transition_to_{next_state.value}"
                )

        except Exception as e:
            # Log error but don't fail the state transition
            logger.error(f"Error clearing sessions for customer {customer_id}, store {store_id}: {e}")

    def _determine_next_state(self, current_state: CustomerJourneyState, event_type: str):
        transitions = {
            CustomerJourneyState.BROWSING: {
                "product_view": (CustomerJourneyState.BROWSING, StateTransitionReason.PRODUCT_VIEW),
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
            CustomerJourneyState.CART_ACTIVE: {
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
            CustomerJourneyState.CHECKOUT_ACTIVE: {
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
            CustomerJourneyState.PURCHASED: {
                "product_view": (CustomerJourneyState.BROWSING, StateTransitionReason.PRODUCT_VIEW),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
            },
            CustomerJourneyState.RE_ENGAGED: {
                "product_view": (CustomerJourneyState.BROWSING, StateTransitionReason.PRODUCT_VIEW),
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
            CustomerJourneyState.COOLDOWN: {
                "product_view": (CustomerJourneyState.BROWSING, StateTransitionReason.PRODUCT_VIEW),
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
            CustomerJourneyState.UNKNOWN: {
                "product_view": (CustomerJourneyState.BROWSING, StateTransitionReason.PRODUCT_VIEW),
                "add_to_cart": (CustomerJourneyState.CART_ACTIVE, StateTransitionReason.ADD_TO_CART),
                "checkout_started": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_STARTED),
                "checkout_updated": (CustomerJourneyState.CHECKOUT_ACTIVE, StateTransitionReason.CHECKOUT_UPDATED),
                "purchase_completed": (CustomerJourneyState.PURCHASED, StateTransitionReason.PURCHASE_COMPLETED),
            },
        }
        return transitions.get(current_state, {}).get(event_type)

    def _parse_dt(self, val):
        if isinstance(val, datetime):
            return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        if isinstance(val, str):
            try:
                return datetime.fromisoformat(val.replace("Z", "+00:00"))
            except Exception:
                return None
        return None

    def _is_state_expired(self, state_record: Dict) -> bool:
        entered_at = self._parse_dt(state_record.get("entered_at"))
        if not entered_at:
            return False

        try:
            state_enum = CustomerJourneyState(state_record.get("current_state"))
        except Exception:
            state_enum = CustomerJourneyState.UNKNOWN

        ttl = self.state_ttl.get(state_enum, timedelta(hours=24))
        return datetime.now(timezone.utc) - entered_at > ttl
    
    async def get_campaign_eligibility(self, customer_id: str, store_id: str) -> Dict[str, Any]:
        """Get which campaigns are eligible based on current state"""

        current_state = await self.get_current_state(customer_id, store_id)
        current_state_value = current_state.get("current_state", "unknown")
        try:
            state_enum = CustomerJourneyState(current_state_value)
        except ValueError:
            state_enum = CustomerJourneyState.UNKNOWN

        # Campaign eligibility based on state
        campaign_eligibility = {
            CustomerJourneyState.BROWSING: {
                "browse_abandonment": True,
                "re_engagement": True,
                "cart_abandonment": False,
                "checkout_abandonment": False,
                "post_purchase": False
            },
            CustomerJourneyState.CART_ACTIVE: {
                "cart_abandonment": True,
                "browse_abandonment": False,
                "checkout_abandonment": False,
                "re_engagement": True,
                "post_purchase": False
            },
            CustomerJourneyState.CHECKOUT_ACTIVE: {
                "checkout_abandonment": True,
                "cart_abandonment": False,
                "browse_abandonment": False,
                "re_engagement": True,
                "post_purchase": False
            },
            CustomerJourneyState.PURCHASED: {
                "post_purchase": True,
                "browse_abandonment": True,
                "cart_abandonment": False,
                "checkout_abandonment": True,
                "re_engagement": False
            },
            CustomerJourneyState.RE_ENGAGED: {
                "browse_abandonment": True,
                "re_engagement": True,
                "cart_abandonment": True,
                "checkout_abandonment": True,
                "post_purchase": False
            },
            CustomerJourneyState.COOLDOWN: {
                "browse_abandonment": True,
                "re_engagement": False,
                "cart_abandonment": False,
                "checkout_abandonment": False,
                "post_purchase": False
            }
        }

        eligibility = campaign_eligibility.get(state_enum, {})

        if eligibility.get("browse_abandonment", False) or eligibility.get("re_engagement", False):
            try:
                from app.services.cost_control_service import CostControlService
                for feature_key in ("browse_abandonment", "re_engagement"):
                    if eligibility.get(feature_key, False):
                        feature_check = await CostControlService.can_access_feature(
                            UUID(customer_id), feature_key
                        )
                        if not feature_check.get("allowed", False):
                            eligibility = eligibility.copy()
                            eligibility[feature_key] = False
                            logger.info(f"Filtered out {feature_key} for store {store_id}: plan does not support it")
            except Exception as e:
                logger.warning(f"Error checking plan feature access for store {store_id}: {e}")

        if eligibility.get("browse_abandonment", False):
            try:
                product_count = await product_view_tracker.get_session_product_count(
                    UUID(customer_id), UUID(store_id)
                )
                logger.info(
                    f"Product view count check: customer_id={customer_id}, store_id={store_id}, "
                    f"product_count={product_count}, threshold=2, eligible={product_count >= 2}"
                )
                if product_count < 2:
                    # Not enough products viewed, disable browse abandonment
                    eligibility = eligibility.copy()
                    eligibility["browse_abandonment"] = False
                else:
                    abandonment_campaign_metrics.increment_browse_abandonment_sessions_started()
            except Exception as e:
                # On error, keep default eligibility
                logger.error(f"Error checking product view count for eligibility: {e}")

        return {
            "current_state": state_enum.value,
            "eligible_campaigns": [campaign for campaign, eligible in eligibility.items() if eligible],
            "ineligible_campaigns": [campaign for campaign, eligible in eligibility.items() if not eligible],
            "state_entered_at": current_state.get("entered_at", datetime.now(timezone.utc).isoformat())
        }


# =========================================================
# DECISION ENGINE
# =========================================================

# Note: StateBasedAIDecisionEngine has been removed.
# The system now uses AIDecisionEngine from ai_decision_engine.py
# which provides event-driven decision making without state machine dependencies.
# CustomerStateManager is preserved for analytics and insights.
