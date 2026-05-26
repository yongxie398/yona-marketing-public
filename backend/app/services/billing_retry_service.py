"""
Billing Retry Service

Handles retry of failed billing events with exponential backoff.
Prevents revenue loss from transient failures.
"""
import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy import select, update, and_
from sqlalchemy.orm import Session

from app.models.billing import BillingEvent, Invoice
from app.services.shopify_billing_service import ShopifyBillingService
from app.db import engine

logger = logging.getLogger(__name__)


class BillingRetryService:
    """
    Service to retry failed billing events.
    
    Implements exponential backoff:
    - Retry 1: 15 minutes
    - Retry 2: 1 hour
    - Retry 3: 4 hours
    - Retry 4: 12 hours
    - Retry 5+: 24 hours (max)
    
    After max retries (default 5), events are marked as "permanently_failed"
    and require manual intervention.
    """
    
    MAX_RETRIES = 5
    RETRY_DELAYS = [900, 3600, 14400, 43200, 86400]  # seconds: 15min, 1hr, 4hr, 12hr, 24hr
    
    def __init__(self):
        self.enabled = True
        self.running = False
        self.batch_size = 50
        self.retry_interval = 300  # Check every 5 minutes
    
    async def get_failed_events_due_for_retry(self) -> List[BillingEvent]:
        """Get billing events that are due for retry"""
        def _sync():
            with Session(engine) as session:
                now = datetime.now(timezone.utc)
                
                conditions = []
                for retry_count, delay in enumerate(self.RETRY_DELAYS):
                    threshold = now - timedelta(seconds=delay)
                    conditions.append(
                        and_(
                            BillingEvent.billing_status == "failed",
                            BillingEvent.retry_count == retry_count,
                            BillingEvent.last_retry_at <= threshold
                        )
                    )
                
                conditions.append(
                    and_(
                        BillingEvent.billing_status == "failed",
                        BillingEvent.retry_count == 0,
                        BillingEvent.last_retry_at.is_(None)
                    )
                )
                
                from sqlalchemy import or_
                result = session.execute(
                    select(BillingEvent)
                    .where(or_(*conditions))
                    .where(BillingEvent.retry_count < self.MAX_RETRIES)
                    .limit(self.batch_size)
                )
                
                return result.scalars().all()
        return await asyncio.to_thread(_sync)
    
    async def retry_billing_event(self, event: BillingEvent) -> Dict[str, Any]:
        """Retry a single billing event"""
        try:
            logger.info(f"Retrying billing event {event.id} (attempt {event.retry_count + 1})")

            def _check_subscription_inactive():
                with Session(engine) as session:
                    from app.models.billing import Subscription
                    sub = session.query(Subscription).filter(
                        Subscription.store_id == event.store_id
                    ).order_by(Subscription.created_at.desc()).first()
                    if sub and sub.status in ("cancelled", "paused", "expired"):
                        return sub.status
                    return None

            inactive_status = await asyncio.to_thread(_check_subscription_inactive)
            if inactive_status:
                logger.info(f"Skipping billing retry for event {event.id}: store {event.store_id} subscription is {inactive_status}")

                def _sync_sub_inactive():
                    with Session(engine) as session:
                        event_merged = session.merge(event)
                        event_merged.billing_status = "permanently_failed"
                        event_merged.last_retry_at = datetime.now(timezone.utc)
                        event_merged.updated_at = datetime.now(timezone.utc)
                        session.commit()
                try:
                    await asyncio.to_thread(_sync_sub_inactive)
                except Exception:
                    pass

                return {
                    "success": False,
                    "event_id": str(event.id),
                    "retry_count": event.retry_count,
                    "status": "permanently_failed",
                    "error": f"Subscription is {inactive_status}"
                }

            def _check_token_needs_reauth():
                with Session(engine) as session:
                    from app.models.store_sqlalchemy import Store
                    store = session.query(Store).filter(Store.id == event.store_id).first()
                    return getattr(store, 'token_needs_reauth', False) if store else False

            token_needs_reauth = await asyncio.to_thread(_check_token_needs_reauth)
            if token_needs_reauth:
                logger.warning(f"Skipping billing retry for event {event.id}: store {event.store_id} needs re-authorization")

                def _sync_skip():
                    with Session(engine) as session:
                        event_merged = session.merge(event)
                        event_merged.billing_status = "permanently_failed"
                        event_merged.last_retry_at = datetime.now(timezone.utc)
                        event_merged.updated_at = datetime.now(timezone.utc)
                        session.commit()
                try:
                    await asyncio.to_thread(_sync_skip)
                except Exception:
                    pass

                return {
                    "success": False,
                    "event_id": str(event.id),
                    "retry_count": event.retry_count,
                    "status": "permanently_failed",
                    "error": "Store needs re-authorization (refresh token expired)"
                }

            result = await ShopifyBillingService.create_usage_charge(
                store_id=event.store_id,
                description=f"Revenue recovery fee ({event.fee_percentage}%) - Order {event.order_id}",
                price=float(event.calculated_fee),
                reference=f"order_{event.order_id}"
            )
            
            if result.get("success"):
                def _sync_success():
                    with Session(engine) as session:
                        event_merged = session.merge(event)
                        event_merged.billing_status = "charged"
                        event_merged.billed_at = datetime.now(timezone.utc)
                        event_merged.shopify_usage_charge_id = result.get("usage_charge_id")
                        event_merged.updated_at = datetime.now(timezone.utc)

                        if event_merged.invoice_id:
                            invoice = session.get(Invoice, event_merged.invoice_id)
                            if invoice:
                                invoice.status = "paid"
                                invoice.shopify_usage_charge_id = result.get("usage_charge_id")
                                invoice.updated_at = datetime.now(timezone.utc)
                                logger.info(f"Invoice {invoice.id} status updated to 'paid' for billing event {event_merged.id}")
                            else:
                                logger.warning(f"Invoice {event_merged.invoice_id} not found for billing event {event_merged.id}")

                        session.commit()
                await asyncio.to_thread(_sync_success)

                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(event.store_id)

                await self._update_related_tables_on_retry_success(event)

                logger.info(f"Billing event {event.id} successfully charged on retry {event.retry_count + 1}")
                
                return {
                    "success": True,
                    "event_id": str(event.id),
                    "retry_count": event.retry_count + 1,
                    "status": "charged"
                }
            else:
                def _sync_fail():
                    with Session(engine) as session:
                        event_merged = session.merge(event)
                        event_merged.retry_count += 1
                        event_merged.last_retry_at = datetime.now(timezone.utc)
                        event_merged.updated_at = datetime.now(timezone.utc)
                        
                        if event_merged.retry_count >= self.MAX_RETRIES:
                            event_merged.billing_status = "permanently_failed"
                            logger.error(f"Billing event {event_merged.id} permanently failed after {self.MAX_RETRIES} retries")
                        
                        session.commit()
                await asyncio.to_thread(_sync_fail)
                    
                return {
                    "success": False,
                    "event_id": str(event.id),
                    "retry_count": event.retry_count + 1,
                    "status": "permanently_failed" if event.retry_count + 1 >= self.MAX_RETRIES else "failed",
                    "error": result.get("error", "Unknown error")
                }
                    
        except Exception as e:
            from app.core.exceptions import TokenExpiredError
            if isinstance(e, TokenExpiredError):
                logger.warning(f"Billing event {event.id} for store {event.store_id} failed: refresh token expired - {e.reason}")
                from app.services.shopify_token_service import ShopifyTokenService
                ShopifyTokenService._set_token_needs_reauth(event.store_id, True)

                def _sync_token_expired():
                    with Session(engine) as session:
                        event_merged = session.merge(event)
                        event_merged.billing_status = "permanently_failed"
                        event_merged.last_retry_at = datetime.now(timezone.utc)
                        event_merged.updated_at = datetime.now(timezone.utc)
                        session.commit()
                try:
                    await asyncio.to_thread(_sync_token_expired)
                except Exception:
                    pass

                return {
                    "success": False,
                    "event_id": str(event.id),
                    "retry_count": event.retry_count + 1,
                    "status": "permanently_failed",
                    "error": f"Token expired: {e.reason}"
                }

            logger.error(f"Error retrying billing event {event.id}: {e}")
            
            def _sync_error():
                with Session(engine) as session:
                    event_merged = session.merge(event)
                    event_merged.retry_count += 1
                    event_merged.last_retry_at = datetime.now(timezone.utc)
                    event_merged.updated_at = datetime.now(timezone.utc)
                    
                    if event_merged.retry_count >= self.MAX_RETRIES:
                        event_merged.billing_status = "permanently_failed"
                    
                    session.commit()
            try:
                await asyncio.to_thread(_sync_error)
            except Exception:
                pass
                
            return {
                "success": False,
                "event_id": str(event.id),
                "retry_count": event.retry_count + 1,
                "status": event.billing_status,
                "error": str(e)
            }
    
    async def run_retry_cycle(self) -> Dict[str, Any]:
        """Run one retry cycle - process all events due for retry"""
        logger.info("Starting billing retry cycle...")
        
        events = await self.get_failed_events_due_for_retry()
        
        if not events:
            logger.info("No billing events due for retry")
            return {"success": True, "processed": 0, "charged": 0, "failed": 0}
        
        logger.info(f"Found {len(events)} billing events due for retry")

        semaphore = asyncio.Semaphore(5)

        async def _retry_with_semaphore(event):
            async with semaphore:
                return await self.retry_billing_event(event)

        results = await asyncio.gather(
            *[_retry_with_semaphore(e) for e in events]
        )

        charged_count = sum(1 for r in results if r["success"])
        failed_count = sum(1 for r in results if not r["success"])
        
        logger.info(f"Retry cycle complete: {charged_count} charged, {failed_count} still failed")
        
        return {
            "success": True,
            "processed": len(events),
            "charged": charged_count,
            "failed": failed_count
        }
    
    async def run_continuous(self, shutdown_event: asyncio.Event):
        """Run retry service continuously until shutdown"""
        logger.info(f"Billing retry service started (checking every {self.retry_interval}s)")
        self.running = True
        
        while not shutdown_event.is_set():
            try:
                await self.run_retry_cycle()
                
                # Wait for next cycle or shutdown
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.retry_interval
                )
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Error in billing retry service: {e}")
                await asyncio.sleep(self.retry_interval)
        
        self.running = False
        logger.info("Billing retry service stopped")
    
    def stop(self):
        self.running = False
        logger.info("BillingRetryService stop requested")
    
    async def get_retry_stats(self) -> Dict[str, Any]:
        """Get statistics about billing retries"""
        def _sync():
            with Session(engine) as session:
                from sqlalchemy import func
                
                result = session.execute(
                    select(
                        BillingEvent.billing_status,
                        func.count(BillingEvent.id).label("count")
                    )
                    .where(BillingEvent.billing_status.in_(["failed", "permanently_failed"]))
                    .group_by(BillingEvent.billing_status)
                )
                
                status_counts = {row[0]: row[1] for row in result.all()}
                
                retry_result = session.execute(
                    select(
                        BillingEvent.retry_count,
                        func.count(BillingEvent.id).label("count")
                    )
                    .where(BillingEvent.billing_status == "failed")
                    .group_by(BillingEvent.retry_count)
                )
                
                retry_counts = {f"retry_{row[0]}": row[1] for row in retry_result.all()}
                
                return {
                    "failed": status_counts.get("failed", 0),
                    "permanently_failed": status_counts.get("permanently_failed", 0),
                    "by_retry_count": retry_counts,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
        return await asyncio.to_thread(_sync)
    
    async def manually_retry_event(self, event_id: str) -> Dict[str, Any]:
        """Manually retry a specific billing event"""
        def _sync_load():
            with Session(engine) as session:
                from uuid import UUID
                
                result = session.execute(
                    select(BillingEvent).where(BillingEvent.id == UUID(event_id))
                )
                event = result.scalar_one_or_none()
                
                if not event:
                    return None, "Event not found"
                
                if event.billing_status not in ["failed", "permanently_failed"]:
                    return None, f"Event status is {event.billing_status}, cannot retry"
                
                event.retry_count = 0
                event.billing_status = "failed"
                session.commit()
                return event, None
        
        event, error = await asyncio.to_thread(_sync_load)
        
        if error:
            return {"success": False, "error": error}
        
        return await self.retry_billing_event(event)


    async def _update_related_tables_on_retry_success(self, event: BillingEvent) -> None:
        """
        Update aggregate tables when a billing retry succeeds.
        This ensures data consistency across all billing-related tables.
        """
        try:
            from app.services.metrics_aggregation_service import MetricsAggregationService
            from app.services.cost_control_service import CostControlService
            from datetime import date

            # Check if metrics have already been updated for this billing event
            if event.metrics_updated:
                logger.info(f"Metrics already updated for billing event {event.id}, skipping")
                return

            logger.info(f"Updating aggregate tables for successful retry of billing event {event.id}")

            # Update daily metrics for real-time dashboard
            try:
                from app.services.metrics_aggregation_service import utc_to_store_date, _get_store_timezone

                event_timestamp = event.ordered_at or event.created_at
                with Session(engine) as tz_session:
                    store_tz_name = _get_store_timezone(event.store_id, tz_session)
                    event_date = utc_to_store_date(event_timestamp, store_tz_name) if event_timestamp else utc_to_store_date(datetime.now(timezone.utc), store_tz_name)

                await MetricsAggregationService.add_revenue(
                    store_id=event.store_id,
                    target_date=event_date,
                    revenue_amount=float(event.revenue_amount),
                    billable_amount=float(event.revenue_amount),
                    fee_amount=float(event.calculated_fee)
                )
                logger.info(f"Updated daily metrics for store {event.store_id} on {event_date} (store_tz={store_tz_name})")
            except Exception as metrics_e:
                logger.error(f"Failed to update daily metrics for billing event {event.id}: {metrics_e}")
                # Don't raise - we don't want to fail the billing because of metrics

            # Update billing quota and summary recovered revenue
            try:
                # Calculate free tier usage and billable revenue based on billing status
                revenue_amount = float(event.revenue_amount)
                calculated_fee = float(event.calculated_fee)
                
                if event.billing_status == "free_tier":
                    # All revenue covered by free tier
                    free_tier_used = revenue_amount
                    billable_revenue = 0.0
                elif event.billing_status == "first_month_free":
                    # First month free doesn't consume free tier
                    free_tier_used = 0.0
                    billable_revenue = 0.0
                elif event.billing_status in ["billed", "pending"]:
                    free_tier_used = float(event.free_tier_used or 0)
                    billable_revenue = float(event.billable_revenue or 0)
                else:
                    # Default case
                    free_tier_used = 0.0
                    billable_revenue = revenue_amount if calculated_fee > 0 else 0.0
                
                await CostControlService.update_recovered_revenue(
                    store_id=event.store_id,
                    revenue_amount=revenue_amount,
                    free_tier_used=free_tier_used,
                    billable_revenue=billable_revenue,
                    calculated_fee=calculated_fee
                )
                logger.info(f"Updated recovered revenue for store {event.store_id}")
            except Exception as revenue_e:
                logger.error(f"Failed to update recovered revenue for billing event {event.id}: {revenue_e}")
                # Don't raise - we don't want to fail the billing because of quota update

            # Mark metrics as updated to prevent duplicate updates
            try:
                from app.models.billing import BillingEvent as BillingEventSQL
                def _sync_mark():
                    with Session(engine) as session:
                        stmt = (
                            update(BillingEventSQL)
                            .where(BillingEventSQL.id == event.id)
                            .values(metrics_updated=True)
                        )
                        session.execute(stmt)
                        session.commit()
                        logger.info(f"Marked billing event {event.id} as metrics_updated")
                await asyncio.to_thread(_sync_mark)
            except Exception as mark_e:
                logger.error(f"Failed to mark billing event {event.id} as metrics_updated: {mark_e}")
                # Don't raise - the metrics were updated, just couldn't mark the flag

            logger.info(f"Successfully updated all aggregate tables for billing event {event.id}")

        except Exception as e:
            logger.error(f"Error updating related tables for billing event {event.id}: {e}")
            # Don't raise - the billing itself succeeded, we just couldn't update aggregates
            # A background job should reconcile these


billing_retry_service = BillingRetryService()
