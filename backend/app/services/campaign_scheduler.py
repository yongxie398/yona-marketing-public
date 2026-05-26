"""
Campaign Scheduler Service

This service processes scheduled campaigns (like post-purchase follow-ups) 
that are stored in the ai_decisions table with a future scheduled_at timestamp.

It runs periodically to find and execute campaigns that are due.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import engine
from app.services.database_service import db_service
from app.services.messaging_service import messaging_service
from app.services.enhanced_ai_agent import enhanced_ai_agent_service
from app.services.redaction_guard import RedactionGuard
from app.services.customer_state_machine import CustomerJourneyState, StateTransitionReason

logger = logging.getLogger(__name__)


class CampaignScheduler:
    CAMPAIGN_PREFERENCE_MAP = {
        "cart_abandonment": "cart_abandonment",
        "checkout_abandonment": "cart_abandonment",
        "browse_abandonment": "browse_abandonment",
        "post_purchase": "post_purchase",
        "re_engagement": "repeat_purchase",
    }

    """
    Scheduler for processing delayed/scheduled campaigns.
    
    Configuration options (via environment variables or config):
    - CAMPAIGN_SCHEDULER_INTERVAL: How often to check for scheduled campaigns (default: 60 seconds)
    - POST_PURCHASE_DELAY_DAYS: Delay for post-purchase campaigns (default: 1 day)
    - CART_ABANDONMENT_DELAY_HOURS: Delay for cart abandonment (default: 1 hour)
    - CHECKOUT_ABANDONMENT_DELAY_MINUTES: Delay for checkout abandonment (default: 1 minute)
    - BROWSE_ABANDONMENT_DELAY_HOURS: Delay for browse abandonment (default: 4 hours)
    - RE_ENGAGEMENT_DELAY_DAYS: Delay for re-engagement campaigns (default: 0 days)
    """
    
    def __init__(self):
        self.running = False
        self.task = None
        self.interval_seconds = self._get_config_interval()
        self.delay_config = self._get_delay_config()
        logger.info(f"CampaignScheduler initialized with interval: {self.interval_seconds}s")
        
    def _get_config_interval(self) -> int:
        """Get scheduler check interval from config or environment"""
        from app.core.config import settings
        return getattr(settings, 'CAMPAIGN_SCHEDULER_INTERVAL', 60)
    
    def _get_delay_config(self) -> Dict[str, Dict[str, int]]:
        """Get delay configurations for different campaign types"""
        from app.core.config import settings
        
        config = {
            'post_purchase': {
                'days': getattr(settings, 'POST_PURCHASE_DELAY_DAYS', 1),
                'hours': getattr(settings, 'POST_PURCHASE_DELAY_HOURS', 0),
                'minutes': getattr(settings, 'POST_PURCHASE_DELAY_MINUTES', 0),
            },
            'cart_abandonment': {
                'days': getattr(settings, 'CART_ABANDONMENT_DELAY_DAYS', 0),
                'hours': getattr(settings, 'CART_ABANDONMENT_DELAY_HOURS', 1),
                'minutes': getattr(settings, 'CART_ABANDONMENT_DELAY_MINUTES', 0),
            },
            'checkout_abandonment': {
                'days': getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_DAYS', 0),
                'hours': getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_HOURS', 1),
                'minutes': getattr(settings, 'CHECKOUT_ABANDONMENT_DELAY_MINUTES', 0),
            },
            'browse_abandonment': {
                'days': getattr(settings, 'BROWSE_ABANDONMENT_DELAY_DAYS', 0),
                'hours': getattr(settings, 'BROWSE_ABANDONMENT_DELAY_HOURS', 4),
                'minutes': getattr(settings, 'BROWSE_ABANDONMENT_DELAY_MINUTES', 0),
            },
            're_engagement': {
                'days': getattr(settings, 'RE_ENGAGEMENT_DELAY_DAYS', 0),
                'hours': getattr(settings, 'RE_ENGAGEMENT_DELAY_HOURS', 0),
                'minutes': getattr(settings, 'RE_ENGAGEMENT_DELAY_MINUTES', 0),
            }
        }
        
        # Validate all delay values are positive integers
        self._validate_delay_config(config)
        
        return config
    
    def _validate_delay_config(self, config: Dict[str, Dict[str, int]]) -> None:
        """
        Validate delay configuration values.
        All delay values must be non-negative integers.
        """
        for campaign_type, values in config.items():
            for unit, value in values.items():
                if not isinstance(value, int) or value < 0:
                    logger.warning(
                        f"Invalid delay config for {campaign_type}.{unit}: {value}. "
                        f"Expected non-negative integer, using default."
                    )
                    # Reset to safe default
                    values[unit] = 0
    
    async def get_delay_for_campaign(
        self,
        campaign_type: str,
        store_id: Optional[str] = None
    ) -> int:
        """
        Get total delay in minutes for a campaign type.

        Uses global default configuration for all stores.

        Args:
            campaign_type: Type of campaign (e.g., 'cart_abandonment', 'browse_abandonment')
            store_id: Optional store UUID (unused, kept for API compatibility)

        Returns:
            Total delay in minutes
        """
        default_config = {'days': 0, 'hours': 0, 'minutes': 5}
        config = self.delay_config.get(campaign_type, default_config)

        total_minutes = (
            config.get('days', 0) * 24 * 60 +
            config.get('hours', 0) * 60 +
            config.get('minutes', 0)
        )

        logger.info(f"Using global delay for {campaign_type}: {total_minutes} minutes")

        return total_minutes if total_minutes > 0 else 5

    @staticmethod
    def _parse_scheduled_at_string(value: str) -> datetime:
        """Parse a scheduled_at string into a timezone-aware datetime.

        Handles ISO 8601 formats with or without timezone info.
        Naive datetimes are assumed to be UTC.
        """
        cleaned = value.strip()
        if cleaned.endswith('Z'):
            cleaned = cleaned[:-1] + '+00:00'
        try:
            dt = datetime.fromisoformat(cleaned)
        except ValueError:
            logger.warning(f"Could not parse scheduled_at string: {value}, falling back to UTC now")
            return datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    async def start(self, shutdown_event: asyncio.Event = None):
        """Start the scheduler loop
        
        Args:
            shutdown_event: Optional asyncio.Event to signal shutdown
        """
        if self.running:
            logger.warning("CampaignScheduler is already running")
            return
            
        self.running = True
        logger.info("CampaignScheduler started")
        
        while self.running:
            try:
                await self._process_scheduled_campaigns()
            except Exception as e:
                logger.error(f"Error in scheduler loop: {e}", exc_info=True)
            
            if shutdown_event:
                try:
                    await asyncio.wait_for(
                        shutdown_event.wait(),
                        timeout=self.interval_seconds
                    )
                    self.running = False
                    break
                except asyncio.TimeoutError:
                    continue
            else:
                await asyncio.sleep(self.interval_seconds)
        
        self.running = False
    
    def stop(self):
        """Stop the scheduler loop"""
        self.running = False
        logger.info("CampaignScheduler stopped")
    
    async def _process_scheduled_campaigns(self):
        """Find and process campaigns that are due from campaign_execution table

        Uses batch processing with concurrency control for improved throughput.
        Uses FOR UPDATE SKIP LOCKED to prevent duplicate processing across instances.
        """
        now = datetime.now(timezone.utc)

        def _sync():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT ce.id, ce.decision_id, ce.context_id, ce.store_id,
                               ce.campaign_type, ce.scheduled_at, ce.status
                        FROM campaign_execution ce
                        WHERE ce.status = 'pending'
                        AND ce.scheduled_at <= :now
                        ORDER BY ce.scheduled_at ASC
                        LIMIT 100
                        FOR UPDATE SKIP LOCKED
                    """),
                    {"now": now}
                )

                rows = result.fetchall()

                if rows:
                    execution_ids = [row[0] for row in rows]
                    session.execute(
                        text("""
                            UPDATE campaign_execution
                            SET status = 'processing',
                                executed_at = NOW()
                            WHERE id = ANY(CAST(:ids AS uuid[]))
                        """),
                        {"ids": execution_ids}
                    )
                    session.commit()
                return rows
        rows = await asyncio.to_thread(_sync)

        if not rows:
            return

        logger.info(f"Found {len(rows)} scheduled campaigns to process")

        # Convert rows to campaign dictionaries
        campaigns = [
            {
                "execution_id": row[0],
                "decision_id": row[1],
                "context_id": row[2],
                "store_id": row[3],
                "campaign_type": row[4],
                "scheduled_at": row[5]
            }
            for row in rows
        ]

        # Process campaigns in batches with concurrency control
        await self._process_campaign_batch(campaigns)

    async def _process_campaign_batch(self, campaigns: List[Dict[str, Any]], max_concurrency: int = 10):
        """Process a batch of campaigns with controlled concurrency.

        Args:
            campaigns: List of campaign dictionaries to process
            max_concurrency: Maximum number of concurrent campaign executions
        """
        if not campaigns:
            return

        # Create a semaphore to limit concurrent executions
        semaphore = asyncio.Semaphore(max_concurrency)

        async def execute_with_semaphore(campaign: Dict[str, Any]):
            async with semaphore:
                try:
                    await self._execute_campaign(campaign)
                    return {"status": "success", "campaign_id": campaign["execution_id"]}
                except Exception as e:
                    logger.error(f"Error executing campaign {campaign['execution_id']}: {e}", exc_info=True)
                    return {"status": "error", "campaign_id": campaign["execution_id"], "error": str(e)}

        # Process all campaigns concurrently with semaphore control
        tasks = [execute_with_semaphore(campaign) for campaign in campaigns]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Log summary
        success_count = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "success")
        error_count = len(results) - success_count
        logger.info(f"Batch processing complete: {success_count} succeeded, {error_count} failed")
    
    async def _execute_campaign(self, decision: Dict[str, Any]):
        """Execute a scheduled campaign"""
        execution_id = decision["execution_id"]
        decision_id = decision["decision_id"]
        campaign_type = decision["campaign_type"]
        store_id = decision["store_id"]
        context_id = decision["context_id"]
        
        from app.services.platform_safety_service import PlatformSafetyService
        if await PlatformSafetyService.is_system_paused():
            logger.warning(f"System is paused, skipping campaign execution: {decision_id} ({campaign_type})")
            return
        
        logger.info(f"Executing scheduled campaign: execution_id={execution_id}, decision_id={decision_id} ({campaign_type})")
        
        # Get context data if available
        context = await self._get_context_data(context_id)
        logger.info(f"[DEBUG] Context retrieved: type={type(context).__name__}, has_data={context is not None}")
        if context:
            logger.info(f"[DEBUG] Context top-level keys: {list(context.keys())}")
            logger.info(f"[DEBUG] Context customer: {context.get('customer', {})}")
            logger.info(f"[DEBUG] Context store: {context.get('store', {})}")
            logger.info(f"[DEBUG] Context trigger_event: {context.get('trigger_event', {})}")
            logger.info(f"[DEBUG] Context decision: {context.get('decision', {})}")
        
        if context is None:
            logger.warning(f"No context found for campaign {decision_id}, marking as failed")
            await self._update_execution_status(execution_id, "failed", error_message="No context data found")
            return

        if context.get("_gdpr_redacted"):
            logger.info(f"Cancelling campaign {decision_id}: context was redacted by GDPR deletion")
            await self._update_execution_status(execution_id, "cancelled", error_message="Customer data redacted under GDPR")
            return

        if not context.get("customer"):
            logger.warning(f"Context for campaign {decision_id} has no customer data, marking as failed")
            await self._update_execution_status(execution_id, "failed", error_message="Context data is empty or missing customer information (possibly redacted by GDPR deletion)")
            return
        
        customer_id = context.get("customer", {}).get("id")
        if not customer_id:
            logger.warning(f"No customer ID in context for campaign {decision_id}, marking as failed")
            await self._update_execution_status(execution_id, "failed", error_message="No customer ID in context")
            return
        
        if RedactionGuard.is_redacted(context.get("customer", {})):
            logger.info(f"Cancelling campaign for redacted customer {customer_id}, decision {decision_id}")
            await self._update_execution_status(execution_id, "cancelled", error_message="Customer data redacted under GDPR")
            return
        
        # Check if store is paused before executing
        try:
            store_uuid = UUID(str(store_id)) if not isinstance(store_id, UUID) else store_id
            current_store = await db_service.get_store(store_uuid)
            if current_store and hasattr(current_store, 'paused') and current_store.paused:
                logger.info(f"Cancelling campaign for paused store {store_id}, decision {decision_id}")
                await self._update_execution_status(execution_id, "cancelled", error_message="Store is paused")
                return
        except Exception as e:
            logger.warning(f"Could not check store pause status for {store_id}: {e}")
        
        if campaign_type in ("browse_abandonment", "re_engagement"):
            try:
                from app.services.cost_control_service import CostControlService
                store_uuid = UUID(str(store_id)) if not isinstance(store_id, UUID) else store_id
                feature_key = "browse_abandonment" if campaign_type == "browse_abandonment" else "re_engagement"
                feature_check = await CostControlService.can_access_feature(store_uuid, feature_key)
                if not feature_check.get("allowed", False):
                    logger.info(f"Cancelling {campaign_type} campaign for store {store_id}: plan does not support it")
                    await self._update_execution_status(execution_id, "cancelled", error_message=f"Plan does not support {campaign_type}")
                    return
            except Exception as e:
                logger.warning(f"Could not check plan feature access for {store_id}: {e}")
        
        # Re-check email preferences before execution (may have changed since scheduling)
        preference_check = await self._check_email_preferences(customer_id, store_id, campaign_type)
        if not preference_check["allowed"]:
            logger.info(f"Cancelling campaign {decision_id}: customer preference changed - {preference_check['reason']}")
            await self._update_execution_status(execution_id, "cancelled", error_message=preference_check["reason"])
            return

        # Check control group assignment for A/B testing
        if customer_id and store_id:
            from app.services.control_group_service import ControlGroupService
            from sqlalchemy import text as sa_text
            from sqlalchemy.orm import Session as SaSession
            from app.db import engine as db_engine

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
                logger.warning(f"Failed to lookup experiment for control group check: {e}")

            is_control = ControlGroupService.is_control_group(str(customer_id), str(store_id), traffic_allocation=traffic_allocation)
            if is_control:
                logger.info(f"Cancelling campaign for control group customer {customer_id}, decision {decision_id}")
                await self._update_execution_status(execution_id, "cancelled", error_message="Customer in A/B testing control group")
                return
        
        # Log the current context store info for debugging
        store_context = context.get("store", {})
        logger.info(f"Context store data for campaign {decision_id}: {store_context}")
        logger.info(f"Original tenant_id from context: {store_context.get('tenant_id')}")
        
        # Refresh store data to get current tenant_id and platform_store_id
        # The context may have stale data from when it was scheduled
        if store_id:
            try:
                store_uuid = UUID(str(store_id)) if not isinstance(store_id, UUID) else store_id
                current_store = await db_service.get_store(store_uuid)
                if current_store:
                    logger.info(f"Current store data from DB: id={current_store.id}, tenant_id={current_store.tenant_id}, platform_store_id={current_store.platform_store_id}")
                    if "store" not in context:
                        context["store"] = {}
                    # Update tenant_id
                    if current_store.tenant_id:
                        context["store"]["tenant_id"] = str(current_store.tenant_id)
                        logger.info(f"Refreshed store {store_id} with tenant_id {current_store.tenant_id}")
                    else:
                        logger.error(f"Store {store_id} has no tenant_id assigned in database!")
                    # Update platform_store_id (Shopify shop ID for order URLs)
                    if current_store.platform_store_id:
                        context["store"]["platform_store_id"] = current_store.platform_store_id
                        logger.info(f"Refreshed store {store_id} with platform_store_id {current_store.platform_store_id}")

                    if getattr(current_store, 'token_needs_reauth', False):
                        logger.warning(f"Skipping campaign for store {store_id}: refresh token expired, re-authorization required")
                        await self._update_execution_status(execution_id, "failed", error_message="Store refresh token expired - re-authorization required")
                        return

                    if current_store.access_token:
                        from app.services.shopify_token_service import ShopifyTokenService
                        from app.core.exceptions import TokenExpiredError
                        try:
                            valid_token = await ShopifyTokenService.ensure_token_for_scheduling_window(
                                current_store.id, window_hours=2
                            )
                            context["store"]["access_token"] = valid_token
                        except TokenExpiredError as te:
                            logger.warning(f"Skipping campaign for store {store_id}: token expired - {te.reason}")
                            await self._update_execution_status(execution_id, "failed", error_message=f"Store token expired: {te.reason}")
                            return
                else:
                    logger.error(f"Store {store_id} not found in database!")
            except Exception as e:
                logger.error(f"Failed to refresh store data for {store_id}: {e}", exc_info=True)
        
        # Execute the campaign using the enhanced AI agent
        try:
            logger.info(f"[DEBUG] About to execute scheduled campaign: execution_id={execution_id}, decision_id={decision_id}, campaign_type={campaign_type}")
            logger.info(f"[DEBUG] Context keys: {list(context.keys()) if context else 'None'}")
            logger.info(f"[DEBUG] Customer in context: {context.get('customer', {}).get('id') if context else 'N/A'}")
            logger.info(f"[DEBUG] Store in context: {context.get('store', {}).get('id') if context else 'N/A'}")
            logger.info(f"[DEBUG] Decision in context: {context.get('decision', {}).get('decision_type') if context else 'N/A'}")
            result = await enhanced_ai_agent_service.execute_scheduled_campaign(
                decision_id=decision_id,
                store_id=store_id,
                customer_id=customer_id,
                campaign_type=campaign_type,
                context=context
            )
            
            # Check if execution was successful
            if result.get("success"):
                logger.info(f"Campaign execution_id={execution_id}, decision_id={decision_id} executed successfully: {result}")
                await self._update_execution_status(
                    execution_id, 
                    "completed",
                    message_id=result.get("message_id"),
                    error_message=None
                )
                if campaign_type == "re_engagement":
                    await self._transition_to_re_engaged(store_id, customer_id)
            else:
                # Campaign failed but didn't raise exception (e.g., missing email)
                error_msg = result.get("error", "Unknown error")
                logger.error(f"Campaign execution_id={execution_id}, decision_id={decision_id} failed: {error_msg}")
                await self._update_execution_status(execution_id, "failed", error_message=error_msg)
            
        except Exception as e:
            logger.error(f"Failed to execute campaign execution_id={execution_id}, decision_id={decision_id}: {e}")
            await self._update_execution_status(execution_id, "failed", error_message=str(e))

    async def _check_email_preferences(self, customer_id: str, store_id: str, campaign_type: str) -> Dict[str, Any]:
        """Re-check email preferences before executing a scheduled campaign.
        Preferences may have changed since the campaign was scheduled."""
        try:
            def _get_preferences():
                with engine.connect() as conn:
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
                return {"allowed": True, "reason": "No preference record found"}
            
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
                    preference_value = row[field_index] if row[field_index] is not None else False
                    if not preference_value:
                        return {"allowed": False, "reason": f"Customer opted out of {preference_field} emails"}
            
            return {"allowed": True, "reason": "Preference check passed"}
            
        except Exception as e:
            logger.warning(f"Failed to check email preferences for campaign execution: {e}. Blocking (fail-closed).")
            return {"allowed": False, "reason": f"Preference check failed closed: {e}"}

    async def _transition_to_re_engaged(self, store_id: str, customer_id: str):
        """Transition customer journey state to RE_ENGAGED after successful re_engagement email send."""
        try:
            now = datetime.now(timezone.utc).isoformat()
            current_state_row = await db_service.get_customer_journey_state(customer_id, store_id)
            previous_state = current_state_row.get("current_state") if current_state_row else None

            update_data = {
                "customer_id": customer_id,
                "store_id": store_id,
                "current_state": CustomerJourneyState.RE_ENGAGED.value,
                "previous_state": previous_state,
                "transition_reason": StateTransitionReason.EMAIL_CLICKED.value,
                "entered_at": now,
                "updated_at": now
            }
            await db_service.update_customer_journey_state(update_data)
            logger.info(
                f"Customer journey state transitioned to RE_ENGAGED: "
                f"customer_id={customer_id}, store_id={store_id}, previous_state={previous_state}"
            )
        except Exception as e:
            logger.error(
                f"Failed to transition customer to RE_ENGAGED state: "
                f"customer_id={customer_id}, store_id={store_id}, error={e}"
            )

    async def _update_execution_status(
        self, 
        execution_id: str, 
        status: str, 
        error_message: str = None,
        message_id: str = None
    ):
        """Update execution status in campaign_execution table"""
        if status == "completed" and not message_id:
            logger.error(
                f"Attempted to mark execution {execution_id} as completed without message_id. "
                f"Marking as failed instead."
            )
            status = "failed"
            error_message = "Campaign completed but no message was created (message_id is NULL)"
        
        try:
            def _sync():
                with Session(engine) as session:
                    if status == "completed":
                        session.execute(
                            text("""
                                UPDATE campaign_execution 
                                SET status = :status,
                                    executed_at = COALESCE(executed_at, NOW()),
                                    completed_at = NOW(),
                                    message_id = :message_id,
                                    error_message = NULL
                                WHERE id = :execution_id
                            """),
                            {
                                "execution_id": str(execution_id),
                                "status": status,
                                "message_id": str(message_id) if message_id else None
                            }
                        )
                    elif status == "failed":
                        session.execute(
                            text("""
                                UPDATE campaign_execution 
                                SET status = :status,
                                    executed_at = COALESCE(executed_at, NOW()),
                                    error_message = :error_message
                                WHERE id = :execution_id
                            """),
                            {
                                "execution_id": str(execution_id),
                                "status": status,
                                "error_message": error_message
                            }
                        )
                    else:
                        session.execute(
                            text("""
                                UPDATE campaign_execution 
                                SET status = :status,
                                    executed_at = CASE WHEN :status = 'processing' THEN NOW() ELSE executed_at END,
                                    error_message = :error_message,
                                    updated_at = NOW()
                                WHERE id = :execution_id
                            """),
                            {
                                "execution_id": str(execution_id),
                                "status": status,
                                "error_message": error_message
                            }
                        )
                    session.commit()
            await asyncio.to_thread(_sync)
        except Exception as e:
            logger.warning(f"Failed to update execution status for {execution_id}: {e}")

    async def recover_stuck_processing_campaigns(self, stuck_threshold_minutes: int = 30) -> Dict[str, Any]:
        """Detect and recover campaigns stuck in 'processing' status.

        Campaigns that have been in 'processing' for longer than the threshold
        are considered stuck (likely due to process crash or interruption).

        Recovery logic:
        - If a sent message exists for the decision_id → mark as 'completed'
          (the message was actually sent, just the status update was missed)
        - If no sent message exists → mark as 'failed'
          (the execution was interrupted before the message could be created)

        Args:
            stuck_threshold_minutes: Minutes after which a processing record is considered stuck

        Returns:
            Summary of recovery actions taken
        """
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=stuck_threshold_minutes)

        def _find_stuck():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT id, decision_id, store_id, customer_id, campaign_type,
                               scheduled_at, executed_at, created_at
                        FROM campaign_execution
                        WHERE status = 'processing'
                        AND (executed_at IS NULL AND created_at < :cutoff
                             OR executed_at IS NOT NULL AND executed_at < :cutoff)
                        ORDER BY created_at ASC
                        LIMIT 500
                    """),
                    {"cutoff": cutoff}
                )
                return [dict(row._mapping) for row in result.fetchall()]

        try:
            stuck_records = await asyncio.to_thread(_find_stuck)
        except Exception as e:
            logger.error(f"Failed to query stuck processing campaigns: {e}")
            return {"recovered": 0, "error": str(e)}

        if not stuck_records:
            return {"recovered": 0, "stuck_found": 0}

        logger.warning(f"Found {len(stuck_records)} campaign(s) stuck in 'processing' status")

        recovered_completed = 0
        recovered_failed = 0
        errors = 0
        for record in stuck_records:
            execution_id = str(record["id"])
            decision_id = str(record["decision_id"])
            campaign_type = record["campaign_type"]
            executed_at = record.get("executed_at")
            created_at = record.get("created_at")
            stuck_since = executed_at or created_at
            duration_minutes = int((now - stuck_since).total_seconds() / 60) if stuck_since else 0

            try:
                sent_message = await self._find_sent_message_for_decision(decision_id)

                if sent_message:
                    message_id, sent_at = sent_message
                    logger.info(
                        f"Recovering stuck campaign as completed: id={execution_id}, "
                        f"type={campaign_type}, message_id={message_id}, stuck_for={duration_minutes}min"
                    )
                    await self._update_execution_status(
                        execution_id, "completed", message_id=message_id
                    )
                    recovered_completed += 1
                else:
                    error_message = (
                        f"Campaign stuck in processing for {duration_minutes} minutes "
                        f"(threshold: {stuck_threshold_minutes}min). "
                        f"No message was created — execution was interrupted before message delivery."
                    )
                    logger.info(
                        f"Recovering stuck campaign as failed: id={execution_id}, "
                        f"type={campaign_type}, stuck_for={duration_minutes}min"
                    )
                    await self._update_execution_status(
                        execution_id, "failed", error_message=error_message
                    )
                    recovered_failed += 1
            except Exception as e:
                logger.error(f"Failed to recover stuck campaign {execution_id}: {e}")
                errors += 1

        return {
            "recovered": recovered_completed + recovered_failed,
            "recovered_completed": recovered_completed,
            "recovered_failed": recovered_failed,
            "errors": errors,
            "stuck_found": len(stuck_records),
            "threshold_minutes": stuck_threshold_minutes
        }

    async def _find_sent_message_for_decision(self, decision_id: str) -> Optional[tuple]:
        """Check if a sent message exists for a given decision_id.

        Returns:
            Tuple of (message_id, sent_at) if a sent message exists, None otherwise.
        """
        def _sync():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT id, sent_at
                        FROM messages
                        WHERE decision_id = :decision_id
                        AND status = 'sent'
                        ORDER BY sent_at DESC NULLS LAST
                        LIMIT 1
                    """),
                    {"decision_id": decision_id}
                )
                row = result.fetchone()
                if row:
                    return (str(row[0]), row[1])
                return None
        return await asyncio.to_thread(_sync)

    async def _get_context_data(self, context_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve context data for a scheduled campaign"""
        if not context_id:
            return None
        
        def _sync():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT context_payload
                        FROM ai_contexts
                        WHERE id = :context_id
                    """),
                    {"context_id": context_id}
                )
                row = result.fetchone()
                if row and row[0]:
                    import json
                    payload = row[0]
                    if isinstance(payload, dict):
                        return payload
                    elif isinstance(payload, str):
                        try:
                            return json.loads(payload)
                        except json.JSONDecodeError:
                            return None
                return None
        return await asyncio.to_thread(_sync)
    
    async def schedule_campaign(
        self, 
        store_id: str, 
        customer_id: str, 
        campaign_type: str,
        context: Dict[str, Any],
        custom_delay_minutes: Optional[int] = None
    ) -> Optional[str]:
        """
        Schedule a new campaign with appropriate delay.
        
        Args:
            store_id: Store UUID
            customer_id: Customer UUID
            campaign_type: Type of campaign (post_purchase, cart_abandonment, etc.)
            context: Context data for the campaign
            custom_delay_minutes: Optional override for delay (uses config if not provided)
            
        Returns:
            Decision ID if scheduled successfully
        """
        # Check for duplicate pending campaigns of the same type for this customer
        try:
            def _check_duplicate():
                with Session(engine) as session:
                    result = session.execute(
                        text("""
                            SELECT id FROM campaign_execution
                            WHERE store_id = :store_id
                            AND customer_id = :customer_id
                            AND campaign_type = :campaign_type
                            AND status IN ('pending', 'processing')
                            LIMIT 1
                        """),
                        {
                            "store_id": str(store_id),
                            "customer_id": str(customer_id),
                            "campaign_type": campaign_type
                        }
                    )
                    return result.fetchone()
            existing = await asyncio.to_thread(_check_duplicate)
            if existing:
                logger.warning(
                    f"Skipping duplicate {campaign_type} campaign for customer {customer_id} "
                    f"in store {store_id} — pending campaign {existing[0]} already exists"
                )
                return None
        except Exception as e:
            logger.warning(f"Duplicate check failed for {campaign_type}: {e}")

        # Calculate scheduled time
        # Check if AI decision engine provided an optimal scheduled_at in the context
        ai_scheduled_at = None
        if context and "decision" in context:
            decision_data = context.get("decision", {})
            ai_scheduled_at = decision_data.get("scheduled_at")
            if ai_scheduled_at:
                logger.info(f"[DEBUG] Using AI decision engine scheduled_at: {ai_scheduled_at}")

        if ai_scheduled_at:
            # Use the optimal send time from AI decision engine
            scheduled_at = ai_scheduled_at
            delay_minutes = None  # Not applicable when using AI optimal time
        elif custom_delay_minutes is not None:
            delay_minutes = custom_delay_minutes
            scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)
        else:
            delay_minutes = await self.get_delay_for_campaign(campaign_type, store_id)
            scheduled_at = datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)

        # Ensure scheduled_at is a proper timezone-aware datetime
        if scheduled_at is not None:
            if isinstance(scheduled_at, str):
                scheduled_at = self._parse_scheduled_at_string(scheduled_at)
            elif hasattr(scheduled_at, 'tzinfo') and scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

        # Store context first (mandatory - abort if fails)
        context_id = None
        try:
            from app.models.ai_engine import AIContextCreateInternal
            
            event_id = context.get("event_id")
            logger.info(f"[DEBUG] schedule_campaign: event_id from context: {event_id}")
            
            # Determine if this is a synthetic event (e.g., re_engagement_trigger)
            # Synthetic events don't exist in the events table, so we can't use them as FK
            trigger_event = context.get("trigger_event", {})
            is_synthetic_event = trigger_event.get("event_type") == "re_engagement_trigger"
            
            # Only use event_id as trigger_event_id if it's a real event (not synthetic)
            # For synthetic events, we must pass None to avoid FK violation
            if is_synthetic_event:
                trigger_event_id = None
                logger.info(f"[DEBUG] Synthetic event detected (re_engagement), setting trigger_event_id=None")
            elif event_id:
                try:
                    trigger_event_id = UUID(event_id)  # Validate UUID format
                except ValueError as ve:
                    logger.error(f"[DEBUG] Invalid event_id format: {event_id}, error: {ve}")
                    return None
            else:
                trigger_event_id = None
            
            import copy
            sanitized_context = copy.deepcopy(context)
            if "store" in sanitized_context:
                sanitized_context["store"].pop("access_token", None)
                sanitized_context["store"].pop("hmac_secret", None)

            context_data = AIContextCreateInternal(
                store_id=UUID(store_id),
                customer_id=UUID(customer_id),
                trigger_event_id=trigger_event_id,
                context_payload=sanitized_context
            )
            logger.info(f"[DEBUG] schedule_campaign: AIContextCreateInternal created successfully with trigger_event_id={trigger_event_id}")
            
            context_result = await db_service.create_ai_context(context_data)
            if context_result:
                context_id = str(context_result.id)
                logger.info(f"Context stored with ID: {context_id}")
            else:
                logger.error("[DEBUG] db_service.create_ai_context returned None")
                return None  # Abort if context storage fails
        except Exception as e:
            logger.error(f"Failed to store context: {e}", exc_info=True)
            logger.error(f"[DEBUG] Context storage failed for campaign_type={campaign_type}, store_id={store_id}, customer_id={customer_id}")
            return None  # Abort scheduling if context storage fails
        
        # Create decision record
        if delay_minutes is not None:
            decision_reason = f"Scheduled {campaign_type} campaign with {delay_minutes} minute delay"
        else:
            decision_reason = f"Scheduled {campaign_type} campaign at optimal time {scheduled_at}"

        decision = {
            "decision_type": "send",
            "campaign_type": campaign_type,
            "channel": "email",
            "scheduled_at": scheduled_at,
            "decision_reason": decision_reason
        }

        customer_email = None
        customer_name = None
        if context and "customer" in context:
            customer_info = context.get("customer", {})
            customer_email = customer_info.get("email")
            first_name = customer_info.get("first_name", "")
            last_name = customer_info.get("last_name", "")
            if first_name or last_name:
                customer_name = f"{first_name} {last_name}".strip()

        try:
            scheduled = await db_service.schedule_campaign(
                customer_id=customer_id,
                store_id=store_id,
                scheduled_time=scheduled_at,
                decision=decision,
                context_id=context_id,
                customer_email=customer_email,
                customer_name=customer_name
            )

            if scheduled:
                decision_id = scheduled.get('decision_id')
                logger.info(
                    f"Campaign scheduled: campaign_type={campaign_type}, customer_id={customer_id}, "
                    f"store_id={store_id}, scheduled_at={scheduled_at}, delay_minutes={delay_minutes}, "
                    f"decision_id={decision_id}, context_id={context_id}"
                )
                return str(decision_id)

        except Exception as e:
            logger.error(f"Error scheduling campaign: {e}")

        return None


# Singleton instance
campaign_scheduler = CampaignScheduler()
