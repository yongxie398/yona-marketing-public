"""
Subscription Sync Scheduler Service

This service periodically syncs subscription state with Shopify to ensure:
- Scheduled plan changes are applied correctly
- Subscription IDs are synchronized
- Any discrepancies between local and Shopify state are reconciled

It runs periodically to check for and apply any pending changes.
"""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import engine
from app.models.billing import Subscription, Plan
from app.models.store_sqlalchemy import Store

logger = logging.getLogger(__name__)


class SubscriptionSyncScheduler:
    """
    Scheduler for syncing subscription state with Shopify.
    
    Configuration options (via environment variables or config):
    - SUBSCRIPTION_SYNC_INTERVAL: How often to sync subscriptions (default: 300 seconds / 5 minutes)
    
    Responsibilities:
    - Sync scheduled plan changes that may have been missed due to webhook failures
    - Update subscription IDs when they change in Shopify
    - Reconcile subscription status with Shopify
    """
    
    def __init__(self):
        self.running = False
        self.task = None
        self.interval_seconds = self._get_config_interval()
        logger.info(f"SubscriptionSyncScheduler initialized with interval: {self.interval_seconds}s")
    
    def _get_config_interval(self) -> int:
        """Get scheduler check interval from config or environment"""
        from app.core.config import settings
        return getattr(settings, 'SUBSCRIPTION_SYNC_INTERVAL', 300)
    
    async def start(self):
        """Start the scheduler loop"""
        if self.running:
            logger.warning("SubscriptionSyncScheduler is already running")
            return
            
        self.running = True
        logger.info("SubscriptionSyncScheduler started")
        
        while self.running:
            try:
                await self._sync_subscriptions()
            except Exception as e:
                logger.error(f"Error in subscription sync loop: {e}", exc_info=True)
            
            try:
                await self._sync_pending_subscription_status()
            except Exception as e:
                logger.error(f"Error in pending subscription status sync loop: {e}", exc_info=True)
            
            # Wait before next check
            await asyncio.sleep(self.interval_seconds)
    
    def stop(self):
        """Stop the scheduler loop"""
        self.running = False
        logger.info("SubscriptionSyncScheduler stopped")
    
    async def _sync_subscriptions(self):
        """Sync all active subscriptions with Shopify"""
        now = datetime.now(timezone.utc)
        
        def _sync_query():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT s.id, s.store_id, s.plan_id, s.scheduled_plan_id, 
                               s.scheduled_change_date, s.shopify_subscription_id,
                               s.status, s.current_period_end
                        FROM subscriptions s
                        WHERE s.status IN ('active', 'pending')
                        AND s.scheduled_plan_id IS NOT NULL
                        AND s.scheduled_change_date IS NOT NULL
                        AND s.scheduled_change_date <= :now
                        FOR UPDATE SKIP LOCKED
                    """),
                    {"now": now}
                )
                return result.fetchall()
        
        rows = await asyncio.to_thread(_sync_query)
            
        if not rows:
            return
            
        logger.info(f"Found {len(rows)} subscriptions with overdue scheduled changes to sync")

        semaphore = asyncio.Semaphore(4)

        async def _sync_with_semaphore(row):
            async with semaphore:
                try:
                    await self._sync_subscription({
                        "subscription_id": str(row[0]),
                        "store_id": str(row[1]),
                        "current_plan_id": str(row[2]),
                        "scheduled_plan_id": str(row[3]),
                        "scheduled_change_date": row[4],
                        "shopify_subscription_id": row[5],
                        "status": row[6],
                        "current_period_end": row[7]
                    })
                except Exception as e:
                    logger.error(f"Error syncing subscription {row[0]}: {e}", exc_info=True)

        await asyncio.gather(*[_sync_with_semaphore(row) for row in rows])
    
    async def _sync_pending_subscription_status(self):
        """Sync subscription status for pending/failed subscriptions with Shopify.
        
        This handles the case where a user approved a Shopify charge but the callback
        failed (e.g., browser crash), leaving the local status as 'pending' while
        Shopify reports the subscription as 'active'.
        """
        def _query_pending():
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT s.id, s.store_id, s.shopify_subscription_id, s.status
                        FROM subscriptions s
                        WHERE s.status IN ('pending', 'failed')
                        AND s.shopify_subscription_id IS NOT NULL
                        LIMIT 50
                    """)
                )
                return result.fetchall()
        
        rows = await asyncio.to_thread(_query_pending)
        
        if not rows:
            return
        
        logger.info(f"Found {len(rows)} pending/failed subscriptions to check status with Shopify")
        
        semaphore = asyncio.Semaphore(4)
        
        async def _check_and_sync(row):
            async with semaphore:
                try:
                    sub_id = str(row[0])
                    store_id = str(row[1])
                    shopify_sub_id = row[2]
                    local_status = row[3]
                    
                    store = await asyncio.to_thread(lambda: Session(engine).query(Store).filter(Store.id == UUID(store_id)).first())
                    if not store:
                        return
                    
                    if getattr(store, 'token_needs_reauth', False):
                        return
                    
                    from app.services.shopify_billing_service import ShopifyBillingService
                    shopify_details = await ShopifyBillingService.get_app_subscription(UUID(store_id))
                    
                    if not shopify_details.get("success"):
                        return
                    
                    shopify_status = shopify_details.get("status", "").upper()
                    
                    if shopify_status == "ACTIVE" and local_status in ["pending", "failed"]:
                        logger.info(f"Subscription {sub_id} status out of sync: local={local_status}, shopify={shopify_status}. Syncing.")
                        
                        def _sync_status():
                            with Session(engine) as session:
                                sub = session.query(Subscription).filter(
                                    Subscription.id == UUID(sub_id)
                                ).first()
                                if sub and sub.status in ["pending", "failed"]:
                                    old_status = sub.status
                                    sub.status = "active"
                                    sub.cancelled_at = None
                                    sub.updated_at = datetime.now(timezone.utc)
                                    session.commit()
                                    logger.info(f"Synced subscription {sub_id} status from {old_status} to active based on Shopify status")
                                    from app.services.billing_service import BillingService
                                    BillingService.invalidate_store_cache(UUID(store_id))
                        await asyncio.to_thread(_sync_status)
                    elif shopify_status == "FROZEN" and local_status in ["pending", "failed"]:
                        logger.info(f"Subscription {sub_id} status out of sync: local={local_status}, shopify={shopify_status}. Syncing to frozen.")

                        def _sync_to_frozen():
                            with Session(engine) as session:
                                sub = session.query(Subscription).filter(
                                    Subscription.id == UUID(sub_id)
                                ).first()
                                if sub and sub.status in ["pending", "failed"]:
                                    old_status = sub.status
                                    sub.status = "frozen"
                                    sub.updated_at = datetime.now(timezone.utc)
                                    session.commit()
                                    logger.info(f"Synced subscription {sub_id} status from {old_status} to frozen based on Shopify status")
                                store = session.query(Store).filter(Store.id == UUID(store_id)).first()
                                if store and not store.paused:
                                    store.paused = True
                                    session.commit()
                                    logger.info(f"Paused store {store_id} due to frozen subscription")
                                from app.services.billing_service import BillingService
                                BillingService.invalidate_store_cache(UUID(store_id))
                        await asyncio.to_thread(_sync_to_frozen)
                except Exception as e:
                    from app.core.exceptions import TokenExpiredError
                    if isinstance(e, TokenExpiredError):
                        from app.services.shopify_token_service import ShopifyTokenService
                        ShopifyTokenService._set_token_needs_reauth(store_id, True)
                        return
                    logger.error(f"Error checking subscription status for {row[0]}: {e}", exc_info=True)
        
        await asyncio.gather(*[_check_and_sync(row) for row in rows])
    
    async def _sync_subscription(self, subscription_data: Dict[str, Any]):
        """Sync a single subscription with Shopify"""
        subscription_id = subscription_data["subscription_id"]
        store_id = subscription_data["store_id"]
        scheduled_plan_id = subscription_data["scheduled_plan_id"]
        shopify_subscription_id = subscription_data["shopify_subscription_id"]
        
        logger.info(f"Syncing subscription {subscription_id} - scheduled to change to plan {scheduled_plan_id}")
        
        def _sync_lookup():
            with Session(engine) as session:
                store = session.query(Store).filter(Store.id == UUID(store_id)).first()
                if not store:
                    return None, None, None
                
                subscription = session.query(Subscription).filter(
                    Subscription.id == UUID(subscription_id)
                ).first()
                
                if not subscription:
                    return store, None, None
                
                current_plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
                scheduled_plan = session.query(Plan).filter(Plan.id == UUID(scheduled_plan_id)).first()
                
                return store, subscription, (current_plan, scheduled_plan)
        
        store, subscription, plans = await asyncio.to_thread(_sync_lookup)
        
        if not store:
            logger.error(f"Store not found for subscription {subscription_id}")
            return

        if getattr(store, 'token_needs_reauth', False):
            logger.warning(f"Skipping subscription sync for {subscription_id}: store {store_id} needs re-authorization")
            return

        if not subscription:
            logger.error(f"Subscription {subscription_id} not found")
            return
        if not plans or not plans[0] or not plans[1]:
            logger.error(f"Plan not found for subscription {subscription_id}")
            return
        
        current_plan, scheduled_plan = plans
        
        # Query Shopify to get current subscription state
        from app.services.shopify_billing_service import ShopifyBillingService
        
        try:
            shopify_details = await ShopifyBillingService.get_app_subscription(UUID(store_id))
            
            if not shopify_details.get("success"):
                logger.warning(f"Could not get Shopify subscription details for store {store_id}: {shopify_details.get('error')}")
                return
            
            # Check if subscription ID has changed
            current_shopify_id = shopify_details.get("subscription_id")
            if current_shopify_id and shopify_subscription_id != current_shopify_id:
                logger.info(f"Subscription ID changed for store {store_id}: {shopify_subscription_id} -> {current_shopify_id}")
                
                def _sync_update_id():
                    with Session(engine) as session:
                        sub = session.query(Subscription).filter(
                            Subscription.id == UUID(subscription_id)
                        ).first()
                        if sub:
                            sub.shopify_subscription_id = current_shopify_id
                            session.commit()
                            logger.info(f"Updated local subscription {subscription_id} with new Shopify ID")
                await asyncio.to_thread(_sync_update_id)
            
            # Sync subscription status if out of sync with Shopify
            shopify_status = shopify_details.get("status", "").upper()
            local_status = subscription.status.upper() if subscription.status else ""
            if shopify_status == "ACTIVE" and local_status in ["PENDING", "FAILED"]:
                logger.info(f"Subscription {subscription_id} status out of sync: local={local_status}, shopify={shopify_status}. Syncing.")

                def _sync_status():
                    with Session(engine) as session:
                        sub = session.query(Subscription).filter(
                            Subscription.id == UUID(subscription_id)
                        ).first()
                        if sub and sub.status in ["pending", "failed"]:
                            old_status = sub.status
                            sub.status = "active"
                            sub.cancelled_at = None
                            sub.updated_at = datetime.now(timezone.utc)
                            session.commit()
                            logger.info(f"Synced subscription {subscription_id} status from {old_status} to active based on Shopify status")
                            from app.services.billing_service import BillingService
                            BillingService.invalidate_store_cache(UUID(store_id))
                await asyncio.to_thread(_sync_status)
            
            # Check subscription name to verify plan change
            shopify_name = shopify_details.get("name", "")
            logger.info(f"Shopify subscription name: {shopify_name}")
            
            # Check if the scheduled plan change was applied in Shopify
            if scheduled_plan and scheduled_plan.name.lower() in shopify_name.lower():
                logger.info(f"Scheduled plan change verified in Shopify for subscription {subscription_id}")
                
                def _sync_apply_change():
                    with Session(engine) as session:
                        sub = session.query(Subscription).filter(
                            Subscription.id == UUID(subscription_id)
                        ).first()
                        if sub and sub.scheduled_plan_id:
                            old_plan_id = sub.plan_id
                            sub.plan_id = sub.scheduled_plan_id
                            sub.scheduled_plan_id = None
                            sub.scheduled_change_date = None
                            sub.pending_downgrade = False
                            sub.pending_downgrade_plan_id = None
                            sub.pending_downgrade_created_at = None
                            sub.updated_at = datetime.now(timezone.utc)

                            shopify_period_end = shopify_details.get("current_period_end")
                            if shopify_period_end:
                                try:
                                    new_end = datetime.fromisoformat(
                                        str(shopify_period_end).replace('Z', '+00:00')
                                    )
                                    sub.current_period_end = new_end
                                    sub.current_period_start = new_end - timedelta(days=30)
                                except (ValueError, AttributeError):
                                    pass

                            session.commit()
                            logger.info(f"Applied scheduled plan change locally: {old_plan_id} -> {sub.plan_id}")

                            from app.models.billing import Plan
                            new_plan = session.query(Plan).filter(Plan.id == sub.plan_id).first()
                            if new_plan:
                                from app.services.billing_service import BillingService
                                BillingService.sync_tenant_plan(sub.store_id, new_plan.slug, session)

                                from app.services.billing_cycle_manager import BillingCycleManager
                                BillingCycleManager.reset_for_plan_switch(
                                    session=session,
                                    store_id=sub.store_id,
                                    subscription=sub,
                                    new_plan=new_plan,
                                    now=datetime.now(timezone.utc)
                                )
                                session.commit()
                await asyncio.to_thread(_sync_apply_change)
            else:
                logger.warning(f"Scheduled plan change NOT found in Shopify for subscription {subscription_id}. "
                             f"Expected plan name: {scheduled_plan.name if scheduled_plan else 'N/A'}, "
                             f"Shopify name: {shopify_name}")
                
        except Exception as e:
            from app.core.exceptions import TokenExpiredError
            if isinstance(e, TokenExpiredError):
                logger.warning(f"Cannot sync subscription {subscription_id}: refresh token expired - {e.reason}")
                from app.services.shopify_token_service import ShopifyTokenService
                ShopifyTokenService._set_token_needs_reauth(store_id, True)
                return
            logger.error(f"Error syncing subscription {subscription_id} with Shopify: {e}", exc_info=True)
    
    async def sync_single_subscription(self, store_id: UUID) -> Dict[str, Any]:
        try:
            def _sync():
                with Session(engine) as session:
                    subscription = session.query(Subscription).filter(
                        Subscription.store_id == store_id,
                        Subscription.status.in_(["active", "pending"])
                    ).first()
                    
                    if not subscription:
                        return None
                    
                    return {
                        "subscription_id": str(subscription.id),
                        "store_id": str(subscription.store_id),
                        "current_plan_id": str(subscription.plan_id),
                        "scheduled_plan_id": str(subscription.scheduled_plan_id) if subscription.scheduled_plan_id else None,
                        "scheduled_change_date": subscription.scheduled_change_date,
                        "shopify_subscription_id": subscription.shopify_subscription_id,
                        "status": subscription.status,
                        "current_period_end": subscription.current_period_end
                    }
            
            sub_data = await asyncio.to_thread(_sync)
            
            if not sub_data:
                return {"success": False, "message": "No subscription found"}
            
            await self._sync_subscription(sub_data)
            
            return {
                "success": True,
                "message": "Subscription synced successfully",
                "subscription_id": str(subscription.id)
            }
            
        except Exception as e:
            logger.error(f"Error manually syncing subscription for store {store_id}: {e}")
            return {"success": False, "message": str(e)}
    
    async def run_continuous(self, shutdown_event: asyncio.Event):
        """
        Run the scheduler continuously until shutdown event is set.
        This method is used for standalone mode operation.
        
        Args:
            shutdown_event: asyncio.Event that signals when to stop
        """
        logger.info("Subscription sync scheduler continuous mode started")
        
        while not shutdown_event.is_set():
            try:
                await self._sync_subscriptions()
            except Exception as e:
                logger.error(f"Error in subscription sync loop: {e}", exc_info=True)
            
            # Wait for interval or shutdown signal
            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                # Interval passed, continue to next iteration
                continue
        
        logger.info("Subscription sync scheduler continuous mode stopped")


# Singleton instance
subscription_sync_scheduler = SubscriptionSyncScheduler()
