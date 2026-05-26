"""
Subscription Management Service for handling subscription lifecycle.

This service handles subscription lifecycle management including plan changes,
successor creation, and plan detection from subscription names.

NOTE ON BILLING AMOUNTS:
Due to Shopify API limitations, we cannot capture actual billed amounts
from Shopify. The Shopify Billing API does not provide a direct way to query the
actual amount charged to the merchant for a given billing period. Revenue tracking
is handled through the store_billing_summaries and cost_control_service instead.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
import logging

from sqlalchemy.orm import Session

from app.models.billing import Subscription, Plan
from app.models.store_sqlalchemy import Store

logger = logging.getLogger(__name__)


class SubscriptionManagementService:
    """
    Service for managing subscription lifecycle operations.

    This service provides methods for handling plan changes, creating successor
    subscriptions, and detecting plans from Shopify subscription names.

    Note on Billing Data:
    --------------------
    Due to Shopify API limitations, this service does NOT query Shopify for actual
    billed amounts. The Shopify Billing API does not expose the actual invoice amount
    charged to merchants. Attempting to capture this data from API responses would
    be misleading as the API only provides:
    - Charge capacity/capped amounts
    - Usage balance information
    - Subscription status and metadata

    The actual billed amount is internal to Shopify's billing system and is not
    available through the Admin or Partner APIs.
    """

    @staticmethod
    async def handle_plan_change(
        predecessor: Subscription,
        new_shopify_data: Dict[str, Any],
        store: Store,
        session: Session
    ) -> Subscription:
        """
        Handle a plan change by updating the existing subscription.

        Due to unique constraint on store_id in the subscriptions table,
        we cannot create a new subscription. Instead, we update the existing one.

        This method:
        1. Detects the new plan using exact name matching (e.g., "Growth" matches only "Growth")
        2. Detects if this is a downgrade by comparing plan prices
        3. Uses SubscriptionSyncService._apply_plan_change_core() for main logic
        4. Does NOT clear pending_downgrade flags (handled by webhook handler)
        5. Does NOT query Shopify API for billing details (see class docstring)

        CRITICAL: Do NOT clear pending_downgrade flags in this method.
        The webhook handler (shopify_webhooks.py:L222-229) handles pending flag cleanup.
        Clearing them here would prevent the webhook handler's logic from executing.

        Args:
            predecessor: The existing subscription being updated
            new_shopify_data: Data from Shopify about the new subscription
            store: The store associated with the subscription
            session: SQLAlchemy session for database operations

        Returns:
            The updated Subscription object
        """
        from app.services.subscription_sync_service import SubscriptionSyncService

        logger.info(
            f"[PLAN_CHANGE] Handling plan change for store {store.id}, "
            f"subscription {predecessor.id}"
        )

        # 1. Detect new plan from subscription name using exact match
        subscription_name = new_shopify_data.get("name", "")
        new_plan = SubscriptionSyncService.detect_plan_exact_match(
            subscription_name, session
        )

        if new_plan:
            new_plan_id = new_plan.id
            logger.info(f"[PLAN_CHANGE] Detected plan (exact match): {new_plan.name} (ID: {new_plan_id})")
        else:
            new_plan_id = predecessor.plan_id
            logger.warning(
                f"[PLAN_CHANGE] Could not detect plan from name '{subscription_name}', "
                f"keeping existing plan_id={new_plan_id}"
            )

        # 2. Detect if this is a downgrade by comparing plan prices
        is_downgrade = False
        if new_plan_id != predecessor.plan_id:
            old_plan = session.query(Plan).filter(Plan.id == predecessor.plan_id).first()
            if old_plan and new_plan:
                old_price = float(old_plan.price_monthly or 0)
                new_price = float(new_plan.price_monthly or 0)
                is_downgrade = new_price < old_price
                logger.info(
                    f"[PLAN_CHANGE] Downgrade detection: old_plan='{old_plan.name}' (${old_price}) "
                    f"-> new_plan='{new_plan.name}' (${new_price}), is_downgrade={is_downgrade}"
                )
            else:
                logger.warning(
                    f"[PLAN_CHANGE] Could not compare plans for downgrade detection: "
                    f"old_plan={old_plan}, new_plan={new_plan}"
                )

        # 3. Use SubscriptionSyncService._apply_plan_change_core() for main logic
        # This handles timing detection, field updates, and period date parsing
        changes_made = await SubscriptionSyncService._apply_plan_change_core(
            subscription=predecessor,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=is_downgrade,
            session=session
        )

        # 4. CRITICAL: Do NOT clear pending_downgrade flags here
        # The webhook handler (shopify_webhooks.py:L222-229) handles this.
        # Clearing pending_downgrade here would prevent the webhook handler's logic from executing.

        logger.info(
            f"[PLAN_CHANGE] Updated subscription {predecessor.id} "
            f"for store {store.id} with plan_id={new_plan_id}, changes_made={changes_made}"
        )

        return predecessor

    @staticmethod
    def _create_successor(
        predecessor: Subscription,
        new_shopify_data: Dict[str, Any],
        session: Session
    ) -> Subscription:
        """
        Create a successor subscription based on predecessor and new Shopify data.

        The successor subscription inherits certain fields from the predecessor
        while receiving updated fields from the new Shopify subscription data.

        Args:
            predecessor: The previous subscription being replaced
            new_shopify_data: Data from Shopify about the new subscription
            session: SQLAlchemy session for database operations

        Returns:
            The newly created successor Subscription object
        """
        logger.info(
            f"[CREATE_SUCCESSOR] Creating successor for predecessor {predecessor.id}"
        )

        # Detect plan from subscription name if available
        plan_id = predecessor.plan_id
        subscription_name = new_shopify_data.get("name", "")

        if subscription_name:
            detected_plan = SubscriptionManagementService.detect_plan_from_name(
                subscription_name, session
            )
            if detected_plan:
                plan_id = detected_plan.id
                logger.info(
                    f"[CREATE_SUCCESSOR] Detected plan '{detected_plan.name}' "
                    f"from subscription name '{subscription_name}'"
                )
            else:
                logger.warning(
                    f"[CREATE_SUCCESSOR] Could not detect plan from name "
                    f"'{subscription_name}', using predecessor's plan"
                )

        # Parse period dates from Shopify data
        current_period_start = None
        current_period_end = None

        if "current_period_start" in new_shopify_data:
            try:
                current_period_start = datetime.fromisoformat(
                    new_shopify_data["current_period_start"].replace("Z", "+00:00")
                )
            except (ValueError, AttributeError) as e:
                logger.warning(
                    f"[CREATE_SUCCESSOR] Could not parse current_period_start: {e}"
                )

        if "current_period_end" in new_shopify_data:
            try:
                current_period_end = datetime.fromisoformat(
                    new_shopify_data["current_period_end"].replace("Z", "+00:00")
                )
            except (ValueError, AttributeError) as e:
                logger.warning(
                    f"[CREATE_SUCCESSOR] Could not parse current_period_end: {e}"
                )

        # Fallback: if current_period_end is not provided, set it first
        if current_period_end is None:
            # Default to 30 days from now based on billing cycle
            cycle_days = 30  # Default to 30 days for monthly billing
            if predecessor.billing_cycle == "yearly":
                cycle_days = 365
            elif predecessor.billing_cycle == "quarterly":
                cycle_days = 90
            current_period_end = datetime.now(timezone.utc) + timedelta(days=cycle_days)
            logger.warning(
                f"[CREATE_SUCCESSOR] current_period_end not provided, setting to {cycle_days} days from now: "
                f"{current_period_end}"
            )

        # Fallback: if current_period_start is not provided, calculate from current_period_end
        if current_period_start is None and current_period_end is not None:
            # Shopify doesn't provide current_period_start, calculate it
            # Use billing_cycle to determine correct cycle length
            cycle_days = 30  # Default to 30 days for monthly billing
            if predecessor.billing_cycle == "yearly":
                cycle_days = 365
            elif predecessor.billing_cycle == "quarterly":
                cycle_days = 90
            current_period_start = current_period_end - timedelta(days=cycle_days)
            logger.info(
                f"[CREATE_SUCCESSOR] Calculated current_period_start from end date "
                f"using {cycle_days} days: {current_period_start}"
            )
        elif current_period_start is None:
            # Ultimate fallback to current time if no end date either
            current_period_start = datetime.now(timezone.utc)
            logger.warning(
                f"[CREATE_SUCCESSOR] No period dates available, using current time as start"
            )

        # Extract Shopify subscription ID
        shopify_subscription_id = new_shopify_data.get("id", "")
        # Remove gid:// prefix if present
        if shopify_subscription_id.startswith("gid://shopify/AppSubscription/"):
            shopify_subscription_id = shopify_subscription_id.replace(
                "gid://shopify/AppSubscription/", ""
            )

        # Create the successor subscription
        successor = Subscription(
            store_id=predecessor.store_id,
            plan_id=plan_id,
            shopify_subscription_id=shopify_subscription_id,
            shopify_recurring_charge_id=shopify_subscription_id,  # Backward compatibility
            status="active",
            billing_cycle=predecessor.billing_cycle or "monthly",
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            # Inherit the original subscription start date
            original_subscription_started_at=predecessor.original_subscription_started_at,
        )

        session.add(successor)
        session.flush()  # Flush to get the ID assigned

        logger.info(
            f"[CREATE_SUCCESSOR] Created successor subscription {successor.id} "
            f"with plan_id={plan_id}, status=active"
        )

        return successor

    @staticmethod
    def detect_plan_from_name(
        subscription_name: str,
        session: Session
    ) -> Optional[Plan]:
        """
        Detect the plan from a Shopify subscription name.

        Shopify subscription names typically follow the pattern:
        "Yona Marketing - {Plan Name}"

        This method extracts the plan identifier (the part after "-")
        and queries the Plan table for a matching name.

        Args:
            subscription_name: The subscription name from Shopify
            session: SQLAlchemy session for database operations

        Returns:
            Plan object if found, None otherwise
        """
        if not subscription_name:
            logger.debug("[DETECT_PLAN] Empty subscription name provided")
            return None

        logger.debug(
            f"[DETECT_PLAN] Detecting plan from subscription name: '{subscription_name}'"
        )

        # Extract plan identifier from name (after "-")
        plan_identifier = None

        if "-" in subscription_name:
            # Split by "-" and take the last part, strip whitespace
            parts = subscription_name.rsplit("-", 1)
            if len(parts) == 2:
                plan_identifier = parts[1].strip()
                logger.debug(
                    f"[DETECT_PLAN] Extracted plan identifier: '{plan_identifier}'"
                )
        else:
            # If no "-", use the whole name as the identifier
            plan_identifier = subscription_name.strip()
            logger.debug(
                f"[DETECT_PLAN] No delimiter found, using full name: '{plan_identifier}'"
            )

        if not plan_identifier:
            logger.warning(
                f"[DETECT_PLAN] Could not extract plan identifier from '{subscription_name}'"
            )
            return None

        # Query for matching plan (case-insensitive)
        plan = session.query(Plan).filter(
            Plan.is_active == True
        ).filter(
            Plan.name.ilike(f"%{plan_identifier}%")
        ).first()

        if plan:
            logger.info(
                f"[DETECT_PLAN] Found matching plan '{plan.name}' (id={plan.id}) "
                f"for identifier '{plan_identifier}'"
            )
            return plan

        # Try matching by slug as fallback
        plan = session.query(Plan).filter(
            Plan.is_active == True
        ).filter(
            Plan.slug.ilike(f"%{plan_identifier.lower().replace(' ', '_')}%")
        ).first()

        if plan:
            logger.info(
                f"[DETECT_PLAN] Found matching plan by slug '{plan.name}' (id={plan.id}) "
                f"for identifier '{plan_identifier}'"
            )
            return plan

        logger.warning(
            f"[DETECT_PLAN] No matching plan found for identifier '{plan_identifier}'"
        )
        return None


# Singleton instance for convenient access
subscription_management_service = SubscriptionManagementService()
