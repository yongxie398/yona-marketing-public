"""Cancellation Sync Service

This service periodically checks for subscriptions that have passed their
effective date (current_period_end) and updates their status from 
'pending_cancellation' to 'cancelled'.
"""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Any
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine

logger = logging.getLogger(__name__)


class CancellationSyncService:
    """
    Service for syncing cancellation status with Shopify at effective date.
    
    Configuration options (via environment variables):
    - CANCELLATION_SYNC_ENABLED: Whether sync is enabled (default: true)
    - CANCELLATION_SYNC_INTERVAL: How often to check (seconds, default: 3600 = 1 hour)
    """
    
    def __init__(self):
        self.enabled = self._get_config_enabled()
        self.interval_seconds = self._get_config_interval()
        self.running = False
        logger.info(f"CancellationSyncService initialized: enabled={self.enabled}, interval={self.interval_seconds}s")
    
    def _get_config_enabled(self) -> bool:
        """Get enabled status from config or environment"""
        return os.getenv('CANCELLATION_SYNC_ENABLED', 'true').lower() == 'true'
    
    def _get_config_interval(self) -> int:
        """Get sync interval from config or environment"""
        return int(os.getenv('CANCELLATION_SYNC_INTERVAL', '3600'))  # Default: 1 hour
    
    async def run_continuous(self, shutdown_event: asyncio.Event):
        """Run the sync service continuously until shutdown signal"""
        if not self.enabled:
            logger.info("Cancellation sync service is disabled")
            return
        
        self.running = True
        logger.info(f"Cancellation sync service started (interval: {self.interval_seconds}s)")
        
        while not shutdown_event.is_set() and self.running:
            try:
                await self.sync_expired_cancellations()
                
                # Wait for next interval or shutdown
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.interval_seconds
                )
            except asyncio.TimeoutError:
                # Normal timeout, continue to next iteration
                continue
            except Exception as e:
                logger.error(f"Error in cancellation sync: {e}", exc_info=True)
                # Wait a bit before retrying on error
                await asyncio.sleep(60)
        
        logger.info("Cancellation sync service stopped")
    
    async def sync_expired_cancellations(self):
        try:
            def _sync():
                with Session(engine) as session:
                    result = session.execute(text("""
                        SELECT id, current_period_end, store_id
                        FROM subscriptions 
                        WHERE status = 'pending_cancellation'
                        AND current_period_end <= NOW()
                        FOR UPDATE SKIP LOCKED
                    """))
                    
                    expired = result.fetchall()
                    
                    if not expired:
                        return []
                    
                    updated = []
                    for row in expired:
                        subscription_id = row[0]
                        current_period_end = row[1]
                        
                        session.execute(text("""
                            UPDATE subscriptions 
                            SET status = 'cancelled', 
                                cancelled_at = NOW(),
                                updated_at = NOW()
                            WHERE id = :id
                        """), {"id": subscription_id})
                        
                        logger.info(
                            f"Subscription {subscription_id} marked as cancelled "
                            f"(period ended: {current_period_end})"
                        )
                        updated.append(row)
                    
                    session.commit()
                    return updated
            
            expired = await asyncio.to_thread(_sync)
            
            if not expired:
                logger.debug("No expired cancellations found")
                return
            
            from app.services.billing_service import BillingService
            for row in expired:
                store_id = row[2]
                if store_id:
                    BillingService.invalidate_store_cache(store_id)
            logger.info(f"Cancellation sync completed: {len(expired)} subscriptions updated")
                
        except Exception as e:
            logger.error(f"Error syncing expired cancellations: {e}", exc_info=True)
            raise
    
    def stop(self):
        """Stop the service"""
        self.running = False
        logger.info("Cancellation sync service stop requested")


# Global instance
cancellation_sync_service = CancellationSyncService()
