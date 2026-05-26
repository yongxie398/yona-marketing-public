"""Subscription Resume Service

This service periodically checks for subscriptions that have passed their
pause_end date and automatically resumes them.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Dict, Any
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.billing_constants import get_plan_capped_amount

from app.db import engine
from app.models.billing import Subscription, Plan
from app.models.store_sqlalchemy import Store
from app.services.cancellation_service import CancellationService
from app.services.shopify_billing_service import ShopifyBillingService
from app.services.subscription_sync_service import SubscriptionSyncService

logger = logging.getLogger(__name__)


class SubscriptionResumeService:
    """
    Service for automatically resuming paused subscriptions at their pause_end date.
    
    Configuration options (via environment variables):
    - SUBSCRIPTION_RESUME_ENABLED: Whether auto-resume is enabled (default: true)
    - SUBSCRIPTION_RESUME_INTERVAL: How often to check (seconds, default: 3600 = 1 hour)
    """
    
    def __init__(self):
        self.enabled = self._get_config_enabled()
        self.interval_seconds = self._get_config_interval()
        self.running = False
        logger.info(f"SubscriptionResumeService initialized: enabled={self.enabled}, interval={self.interval_seconds}s")
    
    def _get_config_enabled(self) -> bool:
        """Get enabled status from config or environment"""
        return os.getenv('SUBSCRIPTION_RESUME_ENABLED', 'true').lower() == 'true'
    
    def _get_config_interval(self) -> int:
        """Get sync interval from config or environment"""
        return int(os.getenv('SUBSCRIPTION_RESUME_INTERVAL', '3600'))  # Default: 1 hour
    
    async def run_continuous(self, shutdown_event: asyncio.Event):
        """Run the resume service continuously until shutdown signal"""
        if not self.enabled:
            logger.info("Subscription resume service is disabled")
            return
        
        self.running = True
        logger.info(f"Subscription resume service started (interval: {self.interval_seconds}s)")
        
        while not shutdown_event.is_set() and self.running:
            try:
                await self.resume_expired_pauses()
                
                # Wait for next interval or shutdown
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                # Normal timeout, continue to next iteration
                continue
            except Exception as e:
                logger.error(f"Error in subscription resume: {e}", exc_info=True)
                # Wait a bit before retrying on error
                await asyncio.sleep(60)
        
        logger.info("Subscription resume service stopped")
    
    async def resume_expired_pauses(self):
        try:
            def _find_expired():
                with Session(engine) as session:
                    result = session.execute(text("""
                        SELECT id, store_id, pause_end, status
                        FROM subscriptions 
                        WHERE status IN ('paused', 'pausing')
                        AND pause_end <= NOW()
                        FOR UPDATE SKIP LOCKED
                    """))
                    return result.fetchall()
            
            expired = await asyncio.to_thread(_find_expired)
            
            if not expired:
                logger.debug("No expired pauses found")
                return
            
            resumed_count = 0
            for row in expired:
                subscription_id = row[0]
                store_id = row[1]
                pause_end = row[2]
                status = row[3]
                
                try:
                    if status == "pausing":
                        def _convert_pausing(sid=subscription_id, stid=store_id):
                            with Session(engine) as session:
                                subscription = session.query(Subscription).filter(
                                    Subscription.id == sid
                                ).first()
                                if subscription:
                                    subscription.status = "paused"
                                    session.commit()
                                    return True
                                return False
                        converted = await asyncio.to_thread(_convert_pausing)
                        if converted:
                            from app.services.billing_service import BillingService
                            BillingService.invalidate_store_cache(store_id)
                            logger.info(f"Converted pausing to paused for {subscription_id}")
                    
                    success = await self._auto_resume_subscription(
                        store_id=store_id,
                        subscription_id=subscription_id
                    )
                    
                    if success:
                        logger.info(
                            f"Subscription {subscription_id} automatically resumed "
                            f"(pause ended: {pause_end})"
                        )
                        resumed_count += 1
                    else:
                        logger.warning(
                            f"Failed to automatically resume subscription {subscription_id}"
                        )
                except Exception as e:
                    logger.error(
                        f"Error resuming subscription {subscription_id}: {e}",
                        exc_info=True
                    )
            
            logger.info(f"Auto-resume completed: {resumed_count} subscriptions resumed")
                
        except Exception as e:
            logger.error(f"Error checking for expired pauses: {e}", exc_info=True)
            raise
    
    async def _auto_resume_subscription(self, store_id: UUID, subscription_id: UUID) -> bool:
        """
        Auto-resume a subscription without requiring merchant approval.
        
        Note: This requires Shopify API support for creating subscriptions
        without confirmation. If not available, falls back to creating
        subscription with confirmation URL and notifying merchant.
        """
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.id == subscription_id
            ).first()
            
            if not subscription:
                logger.error(f"Subscription {subscription_id} not found for auto-resume")
                return False
            
            store = session.query(Store).filter(Store.id == store_id).first()
            plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
            
            if not store or not plan:
                logger.error(f"Store or plan not found for auto-resume: store_id={store_id}")
                return False

            if getattr(store, 'token_needs_reauth', False):
                logger.warning(f"Skipping auto-resume for subscription {subscription_id}: store {store_id} needs re-authorization")
                return False

            try:
                # Try to create subscription without confirmation (requires Shopify API support)
                # If not supported, this will fall back to regular creation
                result = await ShopifyBillingService.create_app_subscription(
                    store_id=store_id,
                    plan_name=plan.name,
                    plan_slug=plan.slug,
                    base_price=float(plan.price_monthly),
                    capped_amount=get_plan_capped_amount(plan.slug),
                    trial_days=0
                )
                
                if result.get("success"):
                    # Check if confirmation is required
                    confirmation_url = result.get("confirmation_url")
                    
                    if confirmation_url:
                        # Merchant approval required - send notification email
                        logger.info(f"Auto-resume requires merchant approval for {subscription_id}")
                        await self._send_resume_notification(store, confirmation_url)
                        return False  # Not fully resumed yet
                    else:
                        # No confirmation needed - subscription activated immediately
                        logger.info(f"Auto-resumed subscription {subscription_id} without approval")
                        
                        # Update subscription directly
                        subscription.status = "active"
                        subscription.pause_start = None
                        subscription.pause_end = None
                        subscription.shopify_subscription_id = SubscriptionSyncService.extract_shopify_subscription_id({"id": result.get("subscription_id")})
                        subscription.current_period_start = datetime.now(timezone.utc)
                        subscription.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
                        
                        # Resume store AI Agent
                        store.paused = False
                        
                        session.commit()
                        
                        # Reset billing for the resumed subscription
                        try:
                            from app.services.billing_cycle_manager import BillingCycleManager
                            BillingCycleManager.reset_for_subscription_activation(
                                session=session,
                                store_id=store_id,
                                subscription=subscription,
                                activation_type="resume",
                                now=datetime.now(timezone.utc)
                            )
                            session.commit()
                            logger.info(f"Reset billing for resumed subscription {subscription_id}")
                        except Exception as billing_err:
                            logger.error(f"Failed to reset billing for resumed subscription {subscription_id}: {billing_err}")
                        
                        # Invalidate cache
                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(store_id)
                        
                        return True
                else:
                    logger.error(f"Failed to auto-resume: {result.get('error')}")
                    return False
                    
            except Exception as e:
                from app.core.exceptions import TokenExpiredError
                if isinstance(e, TokenExpiredError):
                    logger.warning(f"Cannot auto-resume subscription {subscription_id} for store {store_id}: refresh token expired - {e.reason}")
                    from app.services.shopify_token_service import ShopifyTokenService
                    ShopifyTokenService._set_token_needs_reauth(store_id, True)
                    return False
                logger.error(f"Error in auto-resume for {subscription_id}: {e}")
                return False
    
    async def _send_resume_notification(self, store, confirmation_url: str):
        """
        Send notification to merchant that subscription needs to be resumed.
        This is a fallback when auto-resume without approval is not possible.
        """
        try:
            # TODO: Implement email notification
            # For now, just log
            logger.info(
                f"Would send resume notification to store {store.id} "
                f"with confirmation URL: {confirmation_url}"
            )
        except Exception as e:
            logger.error(f"Error sending resume notification: {e}")
    
    def stop(self):
        """Stop the service"""
        self.running = False
        logger.info("Subscription resume service stop requested")


# Global instance
subscription_resume_service = SubscriptionResumeService()
