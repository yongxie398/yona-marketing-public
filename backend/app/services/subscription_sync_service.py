"""
Shared Sync Service for Subscription State Management

This service provides centralized state transition logic for subscriptions,
called by both callback and webhook handlers to ensure consistency.
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Tuple
from uuid import UUID
import logging

from sqlalchemy.orm import Session

from app.services.billing_cycle_manager import BillingCycleManager
from app.services.billing_service import BillingService
from app.models.billing import StoreBillingSummary

logger = logging.getLogger(__name__)


class SubscriptionSyncService:
    """
    Centralized service for syncing subscription state from Shopify.
    Called by BOTH callback and webhook handlers.
    """
    
    @staticmethod
    async def sync_from_shopify(
        subscription,
        shopify_data: Dict[str, Any],
        source: str,  # "callback" or "webhook"
        session: Session = None
    ) -> bool:
        """
        Sync subscription state from Shopify data.
        
        Args:
            subscription: Local subscription object
            shopify_data: Data from Shopify API or webhook
            source: "callback" or "webhook" for logging
        
        Returns:
            True if changes were made, False if skipped
        """
        logger.info(f"[SYNC] Called from {source} for subscription {subscription.id}")
        logger.debug(f"[SYNC] Full shopify_data payload: {shopify_data}")
        logger.debug(f"[SYNC] shopify_data keys: {list(shopify_data.keys()) if shopify_data else 'None'}")

        # Parse Shopify's updated_at timestamp if available
        shopify_updated_at = shopify_data.get('updated_at')
        shopify_time = None
        
        if shopify_updated_at:
            try:
                shopify_time = datetime.fromisoformat(
                    shopify_updated_at.replace('Z', '+00:00')
                )
            except (ValueError, AttributeError) as e:
                logger.warning(f"[SYNC] Could not parse updated_at: {e}")
                shopify_updated_at = None  # Clear it so we don't use it
        
        # Always sync shopify_status to Shopify's ground truth, regardless of idempotency
        shopify_raw_status = shopify_data.get('status', '').upper()
        if shopify_raw_status and subscription.shopify_status != shopify_raw_status:
            subscription.shopify_status = shopify_raw_status
            logger.info(f"[SYNC] Updating shopify_status: {getattr(subscription, 'shopify_status', None)} -> {shopify_raw_status}")
            if session:
                session.commit()
        
        # Idempotency check: Only update if Shopify data is newer
        if shopify_time:
            local_time = subscription.updated_at
            
            # Ensure both times are timezone-aware for comparison
            if local_time and local_time.tzinfo is None:
                local_time = local_time.replace(tzinfo=timezone.utc)
            
            if shopify_time <= local_time:
                logger.info(f"[SYNC] Skipping - Shopify data ({shopify_time}) is not newer than local ({local_time})")
                return False
            else:
                logger.info(f"[SYNC] Shopify data ({shopify_time}) is newer than local ({local_time})")
        
        # Capture old state
        old_status = subscription.status
        new_status = shopify_data.get('status', '').lower()
        old_plan_id = subscription.plan_id
        old_period_start = subscription.current_period_start
        old_period_end = subscription.current_period_end
        changes_made = False

        logger.debug(f"[SYNC] Current subscription state: status={old_status}, plan_id={old_plan_id}, period_start={old_period_start}, period_end={old_period_end}")
        logger.debug(f"[SYNC] Incoming Shopify state: status={new_status}, name={shopify_data.get('name')}, period_start={shopify_data.get('current_period_start')}, period_end={shopify_data.get('current_period_end')}")

        # Handle status transitions (only if status changed)
        if old_status != new_status:
            logger.info(f"[SYNC] Status transition: {old_status} -> {new_status}")
            changes_made = SubscriptionSyncService._handle_status_transition(
                subscription, old_status, new_status, shopify_data
            )
        else:
            logger.info(f"[SYNC] No status change ({old_status}), but will check for period date updates")
        
        # CRITICAL: Always clear cancelled_at when status is active
        # This handles cases where subscription was previously cancelled and is now reactivated
        if new_status == "active" and subscription.cancelled_at is not None:
            logger.info(f"[SYNC] Clearing cancelled_at for active subscription")
            subscription.cancelled_at = None
            changes_made = True
        
        # CRITICAL: Always update period dates if Shopify provides them
        # This handles plan changes where status stays 'active' but billing cycle changes
        current_period_start = shopify_data.get('current_period_start')
        current_period_end = shopify_data.get('current_period_end')
        
        # Parse current_period_end first (Shopify always provides this)
        new_end = None
        if current_period_end:
            try:
                new_end = datetime.fromisoformat(
                    current_period_end.replace('Z', '+00:00')
                )
            except (ValueError, AttributeError) as e:
                logger.warning(f"[SYNC] Could not parse current_period_end: {e}")
        
        # Parse current_period_start if provided, otherwise calculate from end or use now
        new_start = None
        if current_period_start:
            try:
                new_start = datetime.fromisoformat(
                    current_period_start.replace('Z', '+00:00')
                )
            except (ValueError, AttributeError) as e:
                logger.warning(f"[SYNC] Could not parse current_period_start: {e}")
        elif new_end:
            # Shopify doesn't provide current_period_start, calculate it
            # Use billing_cycle to determine correct cycle length
            from app.services.billing_cycle_manager import BillingCycleManager
            cycle_days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
            new_start = new_end - timedelta(days=cycle_days)
            logger.info(f"[SYNC] Calculated current_period_start from end date using {cycle_days} days: {new_start}")
        else:
            # CRITICAL: Neither start nor end provided (e.g., webhook with minimal payload)
            # Use current timestamp as fallback for resume operations
            if old_status == "paused" and new_status == "active":
                new_start = datetime.now(timezone.utc)
                logger.warning(f"[SYNC] No period dates provided for resume, using current time: {new_start}")
            
        # If we have start but no end, calculate end from start
        if new_start and not new_end:
            from app.services.billing_cycle_manager import BillingCycleManager
            cycle_days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
            new_end = new_start + timedelta(days=cycle_days)
            logger.info(f"[SYNC] Calculated current_period_end from start date using {cycle_days} days: {new_end}")
        
        # Apply updates if values changed
        if new_start and subscription.current_period_start != new_start:
            logger.info(f"[SYNC] Updating current_period_start: {subscription.current_period_start} -> {new_start}")
            subscription.current_period_start = new_start
            changes_made = True
        
        if new_end and subscription.current_period_end != new_end:
            logger.info(f"[SYNC] Updating current_period_end: {subscription.current_period_end} -> {new_end}")
            subscription.current_period_end = new_end
            changes_made = True
        
        # Update common fields
        shopify_id = SubscriptionSyncService.extract_shopify_subscription_id(shopify_data)
        if shopify_id and shopify_id != subscription.shopify_subscription_id:
            logger.info(f"[SYNC] Updating shopify_subscription_id: {subscription.shopify_subscription_id} -> {shopify_id}")
            subscription.shopify_subscription_id = shopify_id
            # Also update recurring_charge_id to keep them in sync
            subscription.shopify_recurring_charge_id = shopify_id
            changes_made = True
        
        # Update line item ID if available in payload (for usage-based billing)
        line_item_id = SubscriptionSyncService.extract_shopify_line_item_id(shopify_data)
        if line_item_id and line_item_id != subscription.shopify_line_item_id:
            logger.info(f"[SYNC] Updating shopify_line_item_id: {subscription.shopify_line_item_id} -> {line_item_id}")
            subscription.shopify_line_item_id = line_item_id
            changes_made = True

        capped_amount = shopify_data.get('capped_amount')
        if capped_amount is not None:
            try:
                new_capped = float(capped_amount)
                if subscription.shopify_capped_amount != new_capped:
                    logger.info(f"[SYNC] Updating shopify_capped_amount: {subscription.shopify_capped_amount} -> {new_capped}")
                    subscription.shopify_capped_amount = new_capped
                    changes_made = True
            except (ValueError, TypeError) as e:
                logger.warning(f"[SYNC] Could not parse capped_amount '{capped_amount}': {e}")
        
        # Detect and handle plan changes from subscription name
        # This handles immediate upgrades where status stays 'active' but plan changes
        subscription_name = shopify_data.get('name', '')
        shopify_subscription_id = shopify_data.get('id', '')

        if subscription_name:
            detected_plan = SubscriptionSyncService._detect_plan_from_name(subscription_name)
            logger.debug(f"[SYNC] Plan detection: name='{subscription_name}', detected_plan={detected_plan.id if detected_plan else 'None'}, current_plan_id={subscription.plan_id}")

            if detected_plan and detected_plan.id != subscription.plan_id:
                # Check if this is a new Shopify subscription ID (indicates plan change with new subscription)
                current_shopify_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id or ''
                new_shopify_id = shopify_subscription_id.replace('gid://shopify/AppSubscription/', '') if shopify_subscription_id else ''

                # Determine if this is a downgrade by comparing plan prices
                is_downgrade = await SubscriptionSyncService._is_downgrade(
                    subscription.plan_id, detected_plan.id, session
                )
                logger.info(f"[SYNC] Plan change type determined: is_downgrade={is_downgrade}")

                if new_shopify_id and new_shopify_id != current_shopify_id:
                    # This is a plan change with a new Shopify subscription
                    logger.info(f"[SYNC] Plan change with new Shopify subscription detected: "
                               f"Old ID: {current_shopify_id} -> New ID: {new_shopify_id}")
                    logger.info(f"[SYNC] Plan change details: old_plan_id={subscription.plan_id}, new_plan_id={detected_plan.id}, subscription_name='{subscription_name}'")

                    # Update Shopify IDs
                    subscription.shopify_subscription_id = new_shopify_id
                    subscription.shopify_recurring_charge_id = new_shopify_id
                    changes_made = True
                else:
                    # Same Shopify subscription ID, just plan metadata changed
                    logger.info(f"[SYNC] Plan change detected from name '{subscription_name}': "
                               f"{subscription.plan_id} -> {detected_plan.id}")

                # Use handle_plan_change to properly handle the plan change (upgrade or downgrade)
                if session:
                    plan_change_made = await SubscriptionSyncService.handle_plan_change(
                        subscription=subscription,
                        new_plan_id=detected_plan.id,
                        new_shopify_data=shopify_data,
                        is_downgrade=is_downgrade,
                        session=session
                    )
                    if plan_change_made:
                        changes_made = True
                        logger.info(f"[SYNC] Plan change handled successfully via handle_plan_change()")
                else:
                    # Fallback: direct update if no session provided (for backward compatibility)
                    logger.warning(f"[SYNC] No session provided, falling back to direct plan_id update")
                    subscription.plan_id = detected_plan.id
                    changes_made = True
        
        # CRITICAL: Use Shopify's updated_at as the source of truth
        # This ensures that both callback and webhook use the same timestamp
        # for idempotency checks, preventing race conditions
        if shopify_updated_at:
            subscription.updated_at = shopify_time
        else:
            # Fallback: only use NOW() if Shopify doesn't provide updated_at
            subscription.updated_at = datetime.now(timezone.utc)
        
        logger.info(f"[SYNC] Completed from {source}. Changes made: {changes_made}")
        if changes_made:
            logger.info(f"[SYNC] Final subscription state: status={subscription.status}, plan_id={subscription.plan_id}, period_start={subscription.current_period_start}, period_end={subscription.current_period_end}")
        
        # GAP-003 FIX: Reset billing summary and quotas for new/reactivated subscriptions
        # This ensures clean billing state when subscription becomes active
        # CRITICAL: Check billing reset even if no other changes made (for idempotency edge cases)
        if session and new_status == "active":
            try:
                from app.services.billing_cycle_manager import BillingCycleManager
                from app.models.billing import CancellationRequest
                
                # Check if this is a new subscription or reactivation
                # (old_status was not active, new_status is active)
                should_reset_billing = (
                    old_status in ["pending", "cancelled", "paused"] and 
                    new_status == "active"
                )
                
                if should_reset_billing:
                    # Determine activation type
                    activation_type = "new" if old_status == "pending" else "resubscribe" if old_status == "cancelled" else "resume"
                    
                    # For resume operations, ALWAYS reset billing regardless of existing summary
                    # because the paused period's summary is stale and needs to be archived
                    should_skip_reset = False
                    if old_status != "paused":
                        # For new/resubscribe, check if billing was already reset for this period
                        # to avoid duplicate billing summaries
                        existing_open_summary = session.query(StoreBillingSummary).filter(
                            StoreBillingSummary.store_id == subscription.store_id,
                            StoreBillingSummary.status == "open",
                            StoreBillingSummary.billing_period_start == subscription.current_period_start
                        ).first()
                        
                        if existing_open_summary:
                            should_skip_reset = True
                            logger.info(
                                f"[SYNC] Billing summary already exists for period "
                                f"{subscription.current_period_start}, skipping reset"
                            )
                    
                    if not should_skip_reset:
                        logger.info(
                            f"[SYNC] Resetting billing for store {subscription.store_id}: "
                            f"transition from {old_status} to {new_status}"
                        )
                        
                        # Reset billing using BillingCycleManager
                        BillingCycleManager.reset_for_subscription_activation(
                            session=session,
                            store_id=subscription.store_id,
                            subscription=subscription,
                            activation_type=activation_type,
                            now=datetime.now(timezone.utc)
                        )
                        logger.info(f"[SYNC] Billing reset completed for {activation_type}")
                    
                    # GAP-004 FIX: Reverse cancellation request if reactivating
                    if old_status == "cancelled":
                        latest_cancellation = session.query(CancellationRequest).filter(
                            CancellationRequest.store_id == subscription.store_id,
                            CancellationRequest.status == "processed"
                        ).order_by(CancellationRequest.created_at.desc()).first()
                        
                        if latest_cancellation:
                            latest_cancellation.status = "reversed"
                            latest_cancellation.updated_at = datetime.now(timezone.utc)
                            logger.info(
                                f"[SYNC] Reversed cancellation request: {latest_cancellation.id}"
                            )
                    
            except Exception as e:
                logger.error(f"[SYNC] Failed to reset billing or reverse cancellation: {e}")
                # Don't fail the sync if billing reset fails

        if changes_made:
            try:
                BillingService.invalidate_store_cache(subscription.store_id)
                logger.info(f"[SYNC] Invalidated cache for store {subscription.store_id}")
            except Exception as e:
                logger.error(f"[SYNC] Failed to invalidate cache: {e}")

        return changes_made
    
    @staticmethod
    def _handle_status_transition(
        subscription,
        old_status: str,
        new_status: str,
        shopify_data: Dict[str, Any]
    ) -> bool:
        """Handle status-specific transition logic."""
        
        # paused -> active (RESUME)
        if old_status == "paused" and new_status == "active":
            subscription.pause_start = None
            subscription.pause_end = None
            
            # Update period dates from Shopify
            current_period_start = shopify_data.get('current_period_start')
            current_period_end = shopify_data.get('current_period_end')
            
            if current_period_start:
                try:
                    subscription.current_period_start = datetime.fromisoformat(
                        current_period_start.replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(f"Could not parse current_period_start: {e}")
            
            if current_period_end:
                try:
                    subscription.current_period_end = datetime.fromisoformat(
                        current_period_end.replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(f"Could not parse current_period_end: {e}")
            
            subscription.status = new_status
            logger.info(f"[SYNC] Resume: Cleared pause columns and updated period dates")
            return True
        
        # pending -> active (NEW SUBSCRIPTION)
        elif old_status == "pending" and new_status == "active":
            current_period_start = shopify_data.get('current_period_start')
            current_period_end = shopify_data.get('current_period_end')
            
            if current_period_start:
                try:
                    subscription.current_period_start = datetime.fromisoformat(
                        current_period_start.replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(f"Could not parse current_period_start: {e}")
            
            if current_period_end:
                try:
                    subscription.current_period_end = datetime.fromisoformat(
                        current_period_end.replace('Z', '+00:00')
                    )
                except (ValueError, AttributeError) as e:
                    logger.warning(f"Could not parse current_period_end: {e}")
            
            subscription.status = new_status
            logger.info(f"[SYNC] New subscription: Updated period dates")
            return True
        
        # pausing -> paused (webhook handling pause)
        # This MUST come before the general cancelled check
        if old_status == "pausing" and new_status == "cancelled":
            # If a downgrade is in progress, don't convert to pause.
            # Shopify cancels the old subscription during a plan change, which is expected.
            if getattr(subscription, "pending_downgrade", False):
                logger.info(f"[SYNC] Downgrade in progress, preserving pausing status during cancellation")
                return True
            subscription.status = "paused"
            logger.info(f"[SYNC] Converted webhook cancellation to pause")
            return True
        
        # paused + cancelled webhook -> keep paused (don't overwrite to cancelled)
        # This handles the race condition where cancellation_service sets status to 'paused'
        # but the webhook arrives later with 'cancelled' status
        # Note: shopify_status is already synced in sync_from_shopify() before this call
        if old_status == "paused" and new_status == "cancelled":
            logger.info(f"[SYNC] Subscription is paused, ignoring cancelled webhook status")
            return True
        
        # cancelled with pending_cancellation -> active (CANCEL DOWNGRADE)
        # When user cancels a scheduled downgrade, Shopify creates a new subscription
        # and cancels the old one. We need to keep the subscription active.
        elif new_status == "cancelled" and subscription.pending_cancellation:
            subscription.status = "active"
            subscription.pending_downgrade = False
            subscription.pending_downgrade_plan_id = None
            subscription.pending_downgrade_created_at = None
            subscription.pending_cancellation = False
            subscription.pending_cancellation_created_at = None
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[SYNC] Cancelled downgrade: Kept active status and cleared pending flags")
            return True
        
        # active/pending_cancellation -> cancelled (immediate effect)
        # This handles both direct cancellations and webhook confirmations
        elif new_status in ["cancelled", "expired"]:
            subscription.status = new_status
            # Only set cancelled_at if not already set (preserve API call timestamp)
            if not subscription.cancelled_at:
                subscription.cancelled_at = datetime.now(timezone.utc)
            # Clear any pending cancellation flags
            subscription.pending_cancellation = False
            subscription.pending_cancellation_created_at = None
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[SYNC] Cancellation: Updated status to {new_status}, cancelled_at={subscription.cancelled_at}")
            return True
        
        # Default: just update status
        else:
            subscription.status = new_status
            logger.info(f"[SYNC] Default: Updated status to {new_status}")
            return True
    
    @staticmethod
    async def _is_downgrade(
        old_plan_id: UUID,
        new_plan_id: UUID,
        session: Session
    ) -> bool:
        """
        Determine if a plan change is a downgrade by comparing plan prices.

        Args:
            old_plan_id: UUID of the current plan
            new_plan_id: UUID of the new plan
            session: Database session

        Returns:
            True if the new plan is cheaper (downgrade), False otherwise (upgrade)
        """
        from app.models.billing import Plan

        if not session:
            logger.warning("[IS_DOWNGRADE] No session provided, cannot determine downgrade status")
            return False

        try:
            old_plan = session.query(Plan).filter(Plan.id == old_plan_id).first()
            new_plan = session.query(Plan).filter(Plan.id == new_plan_id).first()

            if not old_plan or not new_plan:
                logger.warning(f"[IS_DOWNGRADE] Could not find plans: old_plan={old_plan}, new_plan={new_plan}")
                return False

            old_price = float(old_plan.price_monthly or 0)
            new_price = float(new_plan.price_monthly or 0)

            is_downgrade = new_price < old_price
            logger.info(f"[IS_DOWNGRADE] Comparing prices: old_plan='{old_plan.name}' (${old_price}) -> new_plan='{new_plan.name}' (${new_price}), is_downgrade={is_downgrade}")

            return is_downgrade
        except Exception as e:
            logger.error(f"[IS_DOWNGRADE] Error comparing plans: {e}")
            return False

    @staticmethod
    def _detect_plan_from_name(subscription_name: str) -> Optional[Any]:
        """
        Detect plan from subscription name using case-insensitive matching.
        
        Shopify subscription names follow the pattern: "Yona Marketing - {Plan Name}"
        We extract the plan name and match it against our plan database.
        
        Args:
            subscription_name: The subscription name from Shopify (e.g., "Yona Marketing - Growth")
            
        Returns:
            Plan object if found, None otherwise
        """
        from app.models.billing import Plan
        from sqlalchemy.orm import Session
        from app.db import engine
        
        if not subscription_name:
            return None
        
        name_lower = subscription_name.lower()
        
        with Session(engine) as session:
            plans = session.query(Plan).filter(Plan.is_active.is_(True)).all()
            
            # First pass: exact match after separator (e.g., " - Growth")
            separator = " - "
            if separator in name_lower:
                plan_part = name_lower.split(separator)[-1].strip()
                for plan in plans:
                    if plan.name.lower() == plan_part:
                        return plan
            
            # Second pass: exact name match (case-insensitive)
            for plan in plans:
                if plan.name.lower() == name_lower:
                    return plan
            
            # Third pass: slug match (case-insensitive, exact)
            for plan in plans:
                if plan.slug.lower() == name_lower or plan.slug.lower() in name_lower.split():
                    return plan
        
        return None

    @staticmethod
    async def handle_plan_change(
        subscription,
        new_plan_id: UUID,
        new_shopify_data: Dict[str, Any],
        is_downgrade: bool,
        session: Session
    ) -> bool:
        """
        Handle plan change (upgrade or downgrade) for a subscription.

        Delegates to _apply_plan_change_core() for the actual logic.

        Args:
            subscription: Local subscription object
            new_plan_id: UUID of the new plan
            new_shopify_data: Data from Shopify API or webhook
            is_downgrade: True if this is a downgrade, False for upgrade
            session: Database session

        Returns:
            True if changes were made, False otherwise

        Note:
            The caller is responsible for clearing pending_downgrade flags.
            This method does NOT clear pending flags to maintain separation of concerns.
        """
        change_type = "downgrade" if is_downgrade else "upgrade"
        logger.info(f"[PLAN_CHANGE] Handling {change_type} for subscription {subscription.id}: plan_id={new_plan_id}")

        return await SubscriptionSyncService._apply_plan_change_core(
            subscription=subscription,
            new_plan_id=new_plan_id,
            new_shopify_data=new_shopify_data,
            is_downgrade=is_downgrade,
            session=session
        )

    @staticmethod
    def detect_downgrade_timing(old_period_end: datetime, new_period_start: datetime) -> str:
        logger.info(f"[DOWNGRADE_TIMING] Detecting timing: old_period_end={old_period_end}, new_period_start={new_period_start}")

        if not old_period_end or not new_period_start:
            logger.warning("[DOWNGRADE_TIMING] Missing dates, defaulting to 'immediate'")
            return "immediate"

        tolerance = timedelta(hours=1)

        time_diff = new_period_start - old_period_end
        logger.debug(f"[DOWNGRADE_TIMING] Time difference: {time_diff}")

        if new_period_start < old_period_end:
            logger.info("[DOWNGRADE_TIMING] New period starts before old period ends - immediate downgrade detected")
            return "immediate"

        if abs(time_diff) <= tolerance:
            logger.info("[DOWNGRADE_TIMING] New period starts within 1 hour of old period end - next_cycle downgrade detected")
            return "next_cycle"

        logger.info(f"[DOWNGRADE_TIMING] Time difference ({time_diff}) exceeds tolerance - defaulting to 'immediate'")
        return "immediate"

    @staticmethod
    def detect_plan_exact_match(subscription_name: str, session: Session) -> Optional[Any]:
        """
        Detect plan using exact name matching.

        Uses case-insensitive exact match on Plan.name without wildcards.
        Only returns active plans.

        Args:
            subscription_name: The subscription name to match
            session: Database session

        Returns:
            Plan object if found, None otherwise
        """
        from app.models.billing import Plan

        if not subscription_name or not session:
            return None

        plan = session.query(Plan).filter(
            Plan.name.ilike(subscription_name),
            Plan.is_active == True
        ).first()

        return plan

    @staticmethod
    def extract_shopify_subscription_id(shopify_data: Dict[str, Any]) -> str:
        """
        Extract Shopify subscription ID from shopify data.

        Checks "id" field first, falls back to "admin_graphql_api_id".
        Strips "gid://shopify/AppSubscription/" prefix if present.
        Handles corrupted data with multiple prefixes.

        Args:
            shopify_data: Data from Shopify API or webhook

        Returns:
            Extracted subscription ID or empty string if not found
        """
        shopify_id = shopify_data.get("id", "")

        if not shopify_id:
            shopify_id = shopify_data.get("admin_graphql_api_id", "")

        if shopify_id:
            prefix = "gid://shopify/AppSubscription/"
            # Strip all occurrences of the prefix to handle corrupted data
            while shopify_id.startswith(prefix):
                shopify_id = shopify_id[len(prefix):]

        return shopify_id or ""

    @staticmethod
    def extract_shopify_line_item_id(shopify_data: Dict[str, Any]) -> str:
        """
        Extract and normalize Shopify usage pricing line item ID from shopify data.
        Prioritizes AppUsagePricing line items. Strips GID prefix and query params.
        """
        line_items = shopify_data.get('line_items', [])
        if not line_items or len(line_items) == 0:
            return ""

        raw_id = ""
        has_pricing_details = False
        for item in line_items:
            pricing_details = item.get("plan", {}).get("pricingDetails", {})
            if pricing_details:
                has_pricing_details = True
                if pricing_details.get("__typename") == "AppUsagePricing":
                    raw_id = item.get('id', '')
                    break

        if raw_id:
            pass
        elif has_pricing_details:
            return ""
        else:
            raw_id = line_items[0].get('id', '')

        if not raw_id:
            return ""

        prefix = "gid://shopify/AppSubscriptionLineItem/"
        while raw_id.startswith(prefix):
            raw_id = raw_id[len(prefix):]

        if '?' in raw_id:
            raw_id = raw_id.split('?')[0]

        return raw_id or ""

    @staticmethod
    def parse_period_dates(subscription, shopify_data: Dict[str, Any]) -> Tuple[datetime, datetime]:
        """
        Parse period dates from Shopify data or calculate them.

        Tries to get current_period_start/end from shopify_data.
        Falls back to created_at for period_start.
        Calculates period_end based on interval if not provided.

        Args:
            subscription: Local subscription object (for billing_cycle fallback)
            shopify_data: Data from Shopify API or webhook

        Returns:
            Tuple of (period_start, period_end)
        """
        period_start = None
        period_end = None

        current_period_start = shopify_data.get("current_period_start")
        current_period_end = shopify_data.get("current_period_end")

        if current_period_start:
            try:
                period_start = datetime.fromisoformat(
                    current_period_start.replace("Z", "+00:00")
                )
            except (ValueError, AttributeError):
                logger.warning(f"[PARSE_PERIOD] Could not parse current_period_start: {current_period_start}")

        if current_period_end:
            try:
                period_end = datetime.fromisoformat(
                    current_period_end.replace("Z", "+00:00")
                )
            except (ValueError, AttributeError):
                logger.warning(f"[PARSE_PERIOD] Could not parse current_period_end: {current_period_end}")

        if not period_start:
            if period_end:
                cycle_days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
                period_start = period_end - timedelta(days=cycle_days)
                logger.info(f"[PARSE_PERIOD] Calculated period_start from period_end using {cycle_days} days: {period_start}")
            else:
                created_at = shopify_data.get("created_at")
                if created_at:
                    try:
                        period_start = datetime.fromisoformat(
                            created_at.replace("Z", "+00:00")
                        )
                    except (ValueError, AttributeError):
                        logger.warning(f"[PARSE_PERIOD] Could not parse created_at: {created_at}")
                else:
                    period_start = datetime.now(timezone.utc)
                    logger.warning("[PARSE_PERIOD] No start date found, using current time")

        if not period_end:
            interval = shopify_data.get("billing_interval") or shopify_data.get("interval")

            if interval == "every_30_days":
                period_end = period_start + timedelta(days=30)
            elif interval == "every_90_days":
                period_end = period_start + timedelta(days=90)
            elif interval == "every_365_days":
                period_end = period_start + timedelta(days=365)
            else:
                cycle_days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
                period_end = period_start + timedelta(days=cycle_days)
                logger.debug(f"[PARSE_PERIOD] Calculated period_end using billing_cycle: {cycle_days} days")

        return period_start, period_end

    @staticmethod
    async def _apply_plan_change_core(
        subscription,
        new_plan_id: UUID,
        new_shopify_data: Dict[str, Any],
        is_downgrade: bool,
        session: Session
    ) -> bool:
        """
        Core logic for applying plan changes (upgrade or downgrade).

        Args:
            subscription: Local subscription object
            new_plan_id: UUID of the new plan
            new_shopify_data: Data from Shopify API or webhook
            is_downgrade: True if this is a downgrade, False for upgrade
            session: Database session

        Returns:
            True if changes were made, False otherwise
        """
        changes_made = False
        now = datetime.now(timezone.utc)

        # 1. Handle downgrade timing detection
        old_period_end = subscription.current_period_end
        new_period_start = None

        # Get new_period_start from new_shopify_data
        if "current_period_start" in new_shopify_data:
            try:
                new_period_start = datetime.fromisoformat(
                    new_shopify_data["current_period_start"].replace("Z", "+00:00")
                )
            except (ValueError, AttributeError) as e:
                logger.warning(f"[_APPLY_PLAN_CHANGE] Could not parse current_period_start: {e}")

        # Fallback: calculate from current_period_end if current_period_start not available
        if not new_period_start and "current_period_end" in new_shopify_data:
            try:
                end_dt = datetime.fromisoformat(
                    new_shopify_data["current_period_end"].replace("Z", "+00:00")
                )
                cycle_days = BillingCycleManager.get_cycle_days(subscription.billing_cycle)
                new_period_start = end_dt - timedelta(days=cycle_days)
                logger.info(f"[_APPLY_PLAN_CHANGE] Calculated new_period_start from current_period_end using {cycle_days} days: {new_period_start}")
            except (ValueError, AttributeError) as e:
                logger.warning(f"[_APPLY_PLAN_CHANGE] Could not calculate from current_period_end: {e}")

        if not new_period_start and "created_at" in new_shopify_data:
            try:
                new_period_start = datetime.fromisoformat(
                    new_shopify_data["created_at"].replace("Z", "+00:00")
                )
            except (ValueError, AttributeError) as e:
                logger.warning(f"[_APPLY_PLAN_CHANGE] Could not parse created_at: {e}")

        # Call detect_downgrade_timing() to get timing
        timing = SubscriptionSyncService.detect_downgrade_timing(old_period_end, new_period_start)
        logger.info(f"[_APPLY_PLAN_CHANGE] Downgrade timing detected: {timing}")

        # 2. Based on timing, apply plan change
        # Store original period end before it gets updated
        original_period_end = subscription.current_period_end
        
        if is_downgrade:
            subscription.plan_id = new_plan_id
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Applied immediate downgrade: plan_id={new_plan_id}")
            changes_made = True
        else:
            # Upgrade (not downgrade): always set plan_id = new_plan_id and clear scheduled fields
            subscription.plan_id = new_plan_id
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Applied immediate upgrade: plan_id={new_plan_id}")
            changes_made = True

        # 3. Update period dates using parse_period_dates() helper
        period_start, period_end = SubscriptionSyncService.parse_period_dates(subscription, new_shopify_data)

        if period_start and subscription.current_period_start != period_start:
            subscription.current_period_start = period_start
            logger.info(f"[_APPLY_PLAN_CHANGE] Updated current_period_start: {period_start}")
            changes_made = True

        if period_end and subscription.current_period_end != period_end:
            subscription.current_period_end = period_end
            logger.info(f"[_APPLY_PLAN_CHANGE] Updated current_period_end: {period_end}")
            changes_made = True

        # 4. Update Shopify IDs using extract_shopify_subscription_id() helper
        shopify_id = SubscriptionSyncService.extract_shopify_subscription_id(new_shopify_data)
        if shopify_id:
            if subscription.shopify_subscription_id != shopify_id:
                subscription.shopify_subscription_id = shopify_id
                logger.info(f"[_APPLY_PLAN_CHANGE] Updated shopify_subscription_id: {shopify_id}")
                changes_made = True
            if subscription.shopify_recurring_charge_id != shopify_id:
                subscription.shopify_recurring_charge_id = shopify_id
                logger.info(f"[_APPLY_PLAN_CHANGE] Updated shopify_recurring_charge_id: {shopify_id}")
                changes_made = True

        line_item_id = SubscriptionSyncService.extract_shopify_line_item_id(new_shopify_data)
        if line_item_id and line_item_id != subscription.shopify_line_item_id:
            subscription.shopify_line_item_id = line_item_id
            logger.info(f"[_APPLY_PLAN_CHANGE] Updated shopify_line_item_id: {line_item_id}")
            changes_made = True

        capped_amount = new_shopify_data.get('capped_amount')
        if capped_amount is not None:
            try:
                new_capped = float(capped_amount)
                if subscription.shopify_capped_amount != new_capped:
                    subscription.shopify_capped_amount = new_capped
                    logger.info(f"[_APPLY_PLAN_CHANGE] Updated shopify_capped_amount: {new_capped}")
                    changes_made = True
            except (ValueError, TypeError) as e:
                logger.warning(f"[_APPLY_PLAN_CHANGE] Could not parse capped_amount '{capped_amount}': {e}")

        # 5. Handle pending downgrade flags
        # If this was a pending downgrade, clear the flags appropriately
        if subscription.pending_downgrade:
            subscription.pending_downgrade = False
            subscription.pending_downgrade_plan_id = None
            subscription.pending_downgrade_created_at = None
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Cleared pending downgrade flags and scheduled fields")
            changes_made = True

        # 6. Set status = "active", cancelled_at = None, updated_at = now
        if subscription.status != "active":
            subscription.status = "active"
            logger.info(f"[_APPLY_PLAN_CHANGE] Updated status to: active")
            changes_made = True

        if subscription.cancelled_at is not None:
            subscription.cancelled_at = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Cleared cancelled_at")
            changes_made = True

        # Clear pause fields to ensure subscription is fully active after plan change
        if subscription.pause_start is not None:
            subscription.pause_start = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Cleared pause_start")
            changes_made = True

        if subscription.pause_end is not None:
            subscription.pause_end = None
            logger.info(f"[_APPLY_PLAN_CHANGE] Cleared pause_end")
            changes_made = True

        subscription.updated_at = now

        # 7.5 Sync tenant plan with subscription plan
        try:
            from app.models.billing import Plan as PlanModel
            plan_for_tenant = session.query(PlanModel).filter(PlanModel.id == new_plan_id).first()
            if plan_for_tenant:
                from app.services.billing_service import BillingService
                BillingService.sync_tenant_plan(subscription.store_id, plan_for_tenant.slug, session)
        except Exception as e:
            logger.warning(f"[_APPLY_PLAN_CHANGE] Failed to sync tenant plan: {e}")

        # 8. Reset billing for immediate plan changes
        # This ensures store_billing_summaries and store_billing_quotas reflect the new plan
        should_reset_billing = True

        if should_reset_billing and subscription.status == "active":
            try:
                from app.models.billing import Plan
                new_plan = session.query(Plan).filter(Plan.id == new_plan_id).first()
                if new_plan:
                    BillingCycleManager.reset_for_plan_switch(
                        session=session,
                        store_id=subscription.store_id,
                        subscription=subscription,
                        new_plan=new_plan,
                        now=now
                    )
                    logger.info(
                        f"[_APPLY_PLAN_CHANGE] Reset billing for plan switch: "
                        f"store={subscription.store_id}, plan={new_plan.slug}, "
                        f"free_tier={new_plan.free_tier_amount if new_plan.has_free_tier else 0.0}"
                    )
                    changes_made = True
            except Exception as e:
                logger.error(f"[_APPLY_PLAN_CHANGE] Failed to reset billing for plan change: {e}")
                raise

        # 9. Return True if changes were made
        if changes_made:
            try:
                BillingService.invalidate_store_cache(subscription.store_id)
                logger.info(f"[_APPLY_PLAN_CHANGE] Invalidated cache for store {subscription.store_id}")
            except Exception as e:
                logger.error(f"[_APPLY_PLAN_CHANGE] Failed to invalidate cache: {e}")

        return changes_made
