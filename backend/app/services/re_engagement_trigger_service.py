"""
Re-engagement Trigger Service

Background service that identifies inactive customers and triggers
re-engagement campaigns. Runs as a cron-like job within the scheduler.

Configuration:
- RE_ENGAGEMENT_CHECK_INTERVAL_HOURS: How often to check (default: 24)
- RE_ENGAGEMENT_INACTIVITY_DAYS: Days of inactivity before trigger (default: 45)
- RE_ENGAGEMENT_BATCH_SIZE: Max customers per run (default: 100)
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.services.campaign_scheduler import campaign_scheduler
from app.services.database_service import db_service

logger = logging.getLogger(__name__)


class ReEngagementTriggerService:
    """
    Service to identify inactive customers and trigger re-engagement campaigns.
    
    This service runs periodically (default: daily) to:
    1. Query for customers inactive for 45+ days
    2. Check eligibility (has orders, opted in, no recent re-engagement)
    3. Schedule re-engagement campaigns via campaign_scheduler
    """
    
    def __init__(self):
        self.running = False
        self.interval_hours = self._get_config_interval()
        self.inactivity_days = self._get_inactivity_threshold()
        self.batch_size = self._get_batch_size()
        self.last_run_at = None
        
        logger.info(
            f"ReEngagementTriggerService initialized: "
            f"interval={self.interval_hours}h, "
            f"inactivity_threshold={self.inactivity_days}d, "
            f"batch_size={self.batch_size}"
        )
    
    def _get_config_interval(self) -> int:
        """Get check interval from config or environment"""
        try:
            from app.core.config import settings
            return getattr(settings, 'RE_ENGAGEMENT_CHECK_INTERVAL_HOURS', 24)
        except Exception:
            return 24
    
    def _get_inactivity_threshold(self) -> int:
        """Get inactivity threshold from config"""
        try:
            from app.core.config import settings
            return getattr(settings, 'RE_ENGAGEMENT_INACTIVITY_DAYS', 45)
        except Exception:
            return 45
    
    def _get_batch_size(self) -> int:
        """Get batch size from config"""
        try:
            from app.core.config import settings
            return getattr(settings, 'RE_ENGAGEMENT_BATCH_SIZE', 100)
        except Exception:
            return 100
    
    async def run(self, shutdown_event: asyncio.Event = None):
        self.running = True
        logger.info("ReEngagementTriggerService started")
        
        while self.running:
            try:
                await self._process_inactive_customers()
                self.last_run_at = datetime.now(timezone.utc)
                
                if shutdown_event:
                    try:
                        await asyncio.wait_for(
                            shutdown_event.wait(), 
                            timeout=self.interval_hours * 3600
                        )
                        break
                    except asyncio.TimeoutError:
                        pass
                else:
                    await asyncio.sleep(self.interval_hours * 3600)
                    
            except Exception as e:
                logger.error(f"Error in ReEngagementTriggerService loop: {e}", exc_info=True)
                await asyncio.sleep(3600)
        
        self.running = False
        logger.info("ReEngagementTriggerService stopped")
    
    async def _process_inactive_customers(self):
        """Main processing: find and trigger for inactive customers"""
        logger.info(f"Starting re-engagement check for inactive customers")
        
        try:
            # Get inactive customers
            inactive_customers = await self._get_inactive_customers()
            
            if not inactive_customers:
                logger.info("No inactive customers found")
                return

            logger.info(f"Found {len(inactive_customers)} inactive customers")

            # Batch fetch store statuses to prevent N+1 queries
            store_ids = list(set(c.get("store_id") for c in inactive_customers if c.get("store_id")))
            store_status_cache = {}
            if store_ids:
                try:
                    from uuid import UUID
                    stores = await db_service.get_stores_by_ids([UUID(sid) for sid in store_ids])
                    store_status_cache = {str(sid): {"status": getattr(store, "status", "active"), "paused": getattr(store, "paused", False)} for sid, store in stores.items()}
                    logger.debug(f"Batch fetched {len(store_status_cache)} store statuses")
                except Exception as e:
                    logger.warning(f"Failed to batch fetch store statuses: {e}")

            # Process each customer
            success_count = 0
            skip_count = 0
            error_count = 0

            semaphore = asyncio.Semaphore(10)
            results = []

            async def _process_with_semaphore(customer):
                nonlocal success_count, skip_count, error_count
                async with semaphore:
                    try:
                        result = await self._process_customer(customer, store_status_cache)
                        return result
                    except Exception as e:
                        logger.error(f"Error processing customer {customer.get('id')}: {e}")
                        return "error"

            results = await asyncio.gather(
                *[_process_with_semaphore(c) for c in inactive_customers]
            )

            for r in results:
                if r == "triggered":
                    success_count += 1
                elif r == "skipped":
                    skip_count += 1
                else:
                    error_count += 1

            logger.info(
                f"Re-engagement processing complete: "
                f"triggered={success_count}, skipped={skip_count}, errors={error_count}"
            )
            
        except Exception as e:
            logger.error(f"Error in _process_inactive_customers: {e}", exc_info=True)
    
    async def _get_inactive_customers(self) -> List[Dict[str, Any]]:
        """
        Query for customers who haven't engaged in 30+ days.
        
        Criteria:
        - Has made at least 1 purchase (has orders)
        - No activity in last 30 days
        - Has email and opted in
        - No re-engagement email sent in last 30 days
        """
        threshold_date = datetime.now(timezone.utc) - timedelta(days=self.inactivity_days)
        
        query = text("""
            SELECT 
                c.id,
                c.store_id,
                c.email,
                c.first_name,
                c.last_name,
                c.email_opt_in,
                c.last_activity_at,
                c.last_order_at,
                -- Calculate days since last order
                CASE 
                    WHEN c.last_order_at IS NOT NULL 
                    THEN EXTRACT(DAY FROM (NOW() - c.last_order_at))
                    ELSE NULL 
                END as days_since_last_order,
                s.domain as store_domain,
                s.name as store_name
            FROM customers c
            JOIN stores s ON c.store_id = s.id
            WHERE (
                -- No activity in last 30 days
                (c.last_activity_at IS NULL OR c.last_activity_at < :threshold_date)
                OR 
                -- Or no orders in last 30 days (using last_order_at)
                (c.last_order_at IS NULL OR c.last_order_at < :threshold_date)
            )
            -- Must have made at least 1 purchase
            AND EXISTS (
                SELECT 1 FROM orders o 
                WHERE o.customer_id = c.id 
                LIMIT 1
            )
            -- Has email and opted in
            AND c.email IS NOT NULL 
            AND c.email != ''
            AND c.email_opt_in = true
            -- Not opted out of repeat purchase emails (re_engagement uses repeat_purchase preference)
            AND (
                NOT EXISTS (
                    SELECT 1 FROM email_preferences ep
                    WHERE ep.customer_id = c.id AND ep.store_id = c.store_id
                )
                OR EXISTS (
                    SELECT 1 FROM email_preferences ep
                    WHERE ep.customer_id = c.id AND ep.store_id = c.store_id
                    AND ep.repeat_purchase = true
                )
            )
            -- No recent re-engagement email
            AND NOT EXISTS (
                SELECT 1 FROM messages m
                WHERE m.customer_id = c.id
                AND m.campaign_type = 're_engagement'
                AND m.sent_at > :threshold_date
            )
            -- No pending re-engagement campaign
            AND NOT EXISTS (
                SELECT 1 FROM campaign_execution ce
                JOIN ai_decisions ad ON ce.decision_id = ad.id
                WHERE ce.customer_id = c.id
                AND ad.campaign_type = 're_engagement'
                AND ce.status = 'pending'
            )
            ORDER BY c.last_activity_at ASC NULLS FIRST
            LIMIT :batch_size
            FOR UPDATE SKIP LOCKED
        """)
        
        def _fetch_sync():
            with Session(engine) as session:
                result = session.execute(
                    query,
                    {
                        "threshold_date": threshold_date,
                        "inactivity_days": self.inactivity_days,
                        "batch_size": self.batch_size
                    }
                )
                
                customers = []
                for row in result.fetchall():
                    customers.append({
                        "id": str(row[0]),
                        "store_id": str(row[1]),
                        "email": row[2],
                        "first_name": row[3],
                        "last_name": row[4],
                        "email_opt_in": row[5],
                        "last_activity_at": row[6],
                        "last_order_at": row[7],
                        "days_since_last_order": row[8],
                        "store_domain": row[9],
                        "store_name": row[10]
                    })
                
                return customers
        
        return await asyncio.to_thread(_fetch_sync)
    
    async def _process_customer(self, customer: Dict[str, Any], store_status_cache: Dict[str, Any] = None) -> str:
        """
        Process a single inactive customer.

        Args:
            customer: Customer data dictionary
            store_status_cache: Optional cache of store statuses to avoid N+1 queries

        Returns:
            "triggered" - Campaign was scheduled
            "skipped" - Customer was skipped
        """
        from app.services.platform_safety_service import PlatformSafetyService
        if await PlatformSafetyService.is_system_paused():
            logger.debug("System is paused, skipping customer processing")
            return "skipped"

        customer_id = customer.get("id")
        store_id = customer.get("store_id")

        logger.debug(f"Processing customer: {customer_id}")

        # Double-check eligibility with cache
        if not await self._is_eligible(customer, store_status_cache):
            logger.debug(f"Customer {customer_id} not eligible, skipping")
            return "skipped"
        
        # Build context for the campaign
        context = self._build_context(customer)
        
        # Schedule the campaign
        try:
            decision_id = await campaign_scheduler.schedule_campaign(
                store_id=store_id,
                customer_id=customer_id,
                campaign_type="re_engagement",
                context=context,
                custom_delay_minutes=None  # Use default delay from config
            )
            
            if decision_id:
                logger.info(
                    f"Scheduled re-engagement for customer {customer_id}: "
                    f"decision_id={decision_id}"
                )
                return "triggered"
            else:
                logger.warning(f"Failed to schedule campaign for customer {customer_id}")
                return "skipped"
                
        except Exception as e:
            logger.error(f"Error scheduling campaign for customer {customer_id}: {e}")
            raise
    
    async def _is_eligible(self, customer: Dict[str, Any], store_status_cache: Dict[str, Any] = None) -> bool:
        """
        Check if customer is eligible for re-engagement.

        Rules:
        1. Has made at least 1 purchase
        2. Has email and opted in
        3. No recent re-engagement email
        4. Store is active

        Args:
            customer: Customer data dictionary
            store_status_cache: Optional cache of store statuses to avoid N+1 queries
        """
        # Check basic requirements
        if not customer.get("email"):
            return False

        if not customer.get("email_opt_in"):
            return False

        store_id = customer.get("store_id")
        if not store_id:
            return False

        # Verify store is active and not paused - use cache if available
        try:
            store = None
            if store_status_cache and store_id in store_status_cache:
                cached = store_status_cache[store_id]
                if isinstance(cached, dict):
                    if cached.get("status") != "active":
                        return False
                    if cached.get("paused", False):
                        return False
                    return True
                else:
                    store_status = cached
                    if not store_status or store_status != "active":
                        return False
            else:
                store = await db_service.get_store(UUID(store_id))
                store_status = getattr(store, "status", "active") if store else None
                if not store_status or store_status != "active":
                    return False
                if store and hasattr(store, 'paused') and store.paused:
                    return False
        except Exception as e:
            logger.warning(f"Could not verify store status: {e}")
            return False

        return True
    
    def _build_context(self, customer: Dict[str, Any]) -> Dict[str, Any]:
        """Build context for re-engagement campaign"""
        # Generate a unique event_id for this trigger
        event_id = str(uuid4())
        
        return {
            "event_id": event_id,
            "customer": {
                "id": customer.get("id"),
                "email": customer.get("email"),
                "first_name": customer.get("first_name"),
                "last_name": customer.get("last_name"),
                "email_opt_in": customer.get("email_opt_in"),
                "days_since_last_order": customer.get("days_since_last_order"),
                "last_activity_at": customer.get("last_activity_at").isoformat() if customer.get("last_activity_at") else None
            },
            "store": {
                "id": customer.get("store_id"),
                "name": customer.get("store_name"),
                "domain": customer.get("store_domain")
            },
            "trigger_event": {
                "event_type": "re_engagement_trigger",
                "verb": "re_engagement",
                "payload": {
                    "trigger_reason": "customer_inactivity",
                    "days_inactive": self.inactivity_days,
                    "last_activity_at": customer.get("last_activity_at").isoformat() if customer.get("last_activity_at") else None
                },
                "timestamp": datetime.now(timezone.utc).isoformat()
            },
            "decision": {
                "decision_type": "send",
                "campaign_type": "re_engagement",
                "decision_reason": f"Customer inactive for {self.inactivity_days}+ days"
            }
        }
    
    def stop(self):
        """Stop the service"""
        self.running = False
        logger.info("ReEngagementTriggerService stop requested")


# Singleton instance
re_engagement_trigger_service = ReEngagementTriggerService()
