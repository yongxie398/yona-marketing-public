"""Billing Service for the AI Revenue Agent"""
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone, timedelta
from collections import OrderedDict
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from typing import Tuple
from app.db import engine
from app.models.billing import Plan, Subscription, Invoice, BillingEvent
from app.models.store_sqlalchemy import Store
from app.models.store_billing_quota import StoreBillingQuota
from app.services.shopify_billing_service import ShopifyBillingService
from starlette.concurrency import run_in_threadpool
import uuid
import secrets
import string
import logging
import asyncio

logger = logging.getLogger(__name__)


class BillingCache:
    """In-memory cache with TTL and size limits for billing data."""

    MAX_CACHE_SIZE = 100

    def __init__(self):
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self._ttl: Dict[str, datetime] = {}

    def _cleanup_expired(self):
        now = datetime.now()
        expired_keys = [k for k, exp in self._ttl.items() if now >= exp]
        for key in expired_keys:
            self._cache.pop(key, None)
            del self._ttl[key]

    def get(self, key: str):
        if key in self._cache:
            if datetime.now() < self._ttl.get(key, datetime.min):
                self._cache.move_to_end(key)
                return self._cache[key]
            else:
                del self._cache[key]
                del self._ttl[key]
        return None

    def set(self, key: str, value: Any, ttl_seconds: int = 300):
        self._cleanup_expired()

        if key in self._cache:
            del self._cache[key]
            del self._ttl[key]

        self._cache[key] = value
        self._ttl[key] = datetime.now() + timedelta(seconds=ttl_seconds)

        while len(self._cache) > self.MAX_CACHE_SIZE:
            oldest_key, _ = self._cache.popitem(last=False)
            self._ttl.pop(oldest_key, None)

    def invalidate(self, key_pattern: str):
        keys_to_remove = [k for k in self._cache.keys() if key_pattern in k]
        for key in keys_to_remove:
            del self._cache[key]
            self._ttl.pop(key, None)

    def get_stats(self) -> Dict[str, Any]:
        now = datetime.now()
        expired = sum(1 for exp in self._ttl.values() if now >= exp)
        return {
            "total_entries": len(self._cache),
            "expired_entries": expired,
            "active_entries": len(self._cache) - expired,
            "max_entries": self.MAX_CACHE_SIZE,
        }


billing_cache = BillingCache()


class BillingService:
    """Comprehensive billing service for subscription and payment management"""

    @staticmethod
    async def list_plans(is_active: bool = True) -> List[Plan]:
        """List all available subscription plans"""
        def _sync():
            with Session(engine) as session:
                query = session.query(Plan)
                if is_active:
                    query = query.filter(Plan.is_active == True)
                return query.all()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_plan(plan_id: UUID) -> Optional[Plan]:
        """Get a plan by ID"""
        def _sync():
            with Session(engine) as session:
                return session.query(Plan).filter(Plan.id == plan_id).first()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_plan_by_slug(slug: str) -> Optional[Plan]:
        """Get a plan by slug"""
        def _sync():
            with Session(engine) as session:
                return session.query(Plan).filter(Plan.slug == slug).first()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def create_subscription(store_id: UUID, plan_id: UUID, return_url: Optional[str] = None) -> Tuple[Subscription, Optional[Dict[str, Any]]]:
        """Create a new subscription for a store and set up Shopify billing if needed.

        Returns:
            Tuple of (subscription, shopify_billing_info)
            shopify_billing_info contains confirmation_url if Shopify billing is required
        """
        def _get_existing_and_plan():
            with Session(engine) as session:
                plan = session.query(Plan).filter(Plan.id == plan_id).first()
                if not plan:
                    return None, None, None
                existing = session.query(Subscription).filter(
                    Subscription.store_id == store_id
                ).first()
                store = session.query(Store).filter(Store.id == store_id).first()
                return plan, existing, store

        plan, existing, store = await run_in_threadpool(_get_existing_and_plan)

        if not plan:
            raise ValueError(f"Plan {plan_id} not found")

        is_resubscribe = existing is not None and existing.status == "cancelled" and store and store.onboarding_complete

        if existing and existing.shopify_recurring_charge_id and store:
            try:
                import httpx
                from app.services.shopify_token_service import ShopifyTokenService
                valid_token = await ShopifyTokenService.get_valid_access_token(store.id)
                async with httpx.AsyncClient() as client:
                    get_url = f"https://{store.domain}/admin/api/2026-01/recurring_application_charges/{existing.shopify_recurring_charge_id}.json"
                    headers = {
                        "X-Shopify-Access-Token": valid_token,
                        "Content-Type": "application/json"
                    }
                    get_response = await client.get(get_url, headers=headers)

                    if get_response.status_code == 200:
                        charge_data = get_response.json().get("recurring_application_charge", {})
                        charge_status = charge_data.get("status")

                        if charge_status in ["pending", "accepted"]:
                            delete_url = f"https://{store.domain}/admin/api/2026-01/recurring_application_charges/{existing.shopify_recurring_charge_id}.json"
                            delete_response = await client.delete(delete_url, headers=headers)
                            if delete_response.status_code in [200, 204]:
                                logger.info(f"Cancelled previous Shopify charge {existing.shopify_recurring_charge_id} (status: {charge_status}) for store {store_id}")
                            else:
                                logger.warning(f"Failed to cancel charge {existing.shopify_recurring_charge_id}: {delete_response.status_code}")
                        elif charge_status == "active":
                            logger.warning(f"Charge {existing.shopify_recurring_charge_id} is active and cannot be cancelled via REST API. Merchant should cancel in Shopify Admin.")
                        else:
                            logger.info(f"Charge {existing.shopify_recurring_charge_id} has status '{charge_status}', no cancellation needed")
                    else:
                        logger.warning(f"Could not check charge status: {get_response.status_code}")
            except Exception as e:
                logger.warning(f"Failed to cancel previous Shopify charge for store {store_id}: {e}")

        def _create_or_update_subscription():
            with Session(engine) as session:
                plan_obj = session.query(Plan).filter(Plan.id == plan_id).first()
                existing_sub = session.query(Subscription).filter(
                    Subscription.store_id == store_id
                ).first()

                if existing_sub:
                    if existing_sub.status == "cancelled":
                        from app.models.billing import CancellationRequest
                        latest_cancellation = session.query(CancellationRequest).filter(
                            CancellationRequest.store_id == store_id,
                            CancellationRequest.status == "processed"
                        ).order_by(CancellationRequest.created_at.desc()).first()
                        if latest_cancellation:
                            latest_cancellation.status = "reversed"
                            logger.info(f"Reversed cancellation request {latest_cancellation.id} for resubscribing store {store_id}")

                    existing_sub.plan_id = plan_id
                    existing_sub.status = "pending"
                    existing_sub.updated_at = datetime.now(timezone.utc)
                    existing_sub.current_period_start = datetime.now(timezone.utc)
                    existing_sub.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
                    existing_sub.shopify_recurring_charge_id = None
                    subscription = existing_sub
                else:
                    subscription = Subscription(
                        store_id=store_id,
                        plan_id=plan_id,
                        status="pending",
                        current_period_start=datetime.now(timezone.utc),
                        current_period_end=datetime.now(timezone.utc) + timedelta(days=30),
                        original_subscription_started_at=datetime.now(timezone.utc)
                    )
                    session.add(subscription)

                if plan_obj:
                    BillingService.sync_tenant_plan(store_id, plan_obj.slug, session)

                session.commit()
                session.refresh(subscription)
                session.expunge(subscription)
                BillingService.invalidate_store_cache(store_id)
                return subscription

        subscription = await run_in_threadpool(_create_or_update_subscription)

        shopify_billing_info = None
        try:
            resubscribe_return_url = None
            if is_resubscribe and store:
                from app.services.shopify_billing_service import get_billing_callback_url
                callback_url = get_billing_callback_url()
                shop_domain = store.myshopify_domain or store.domain
                resubscribe_return_url = f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=resubscribe&store_id={store_id}"
                logger.info(f"Resubscribe detected for store {store_id}, using resubscribe callback URL")

            from app.core.billing_constants import get_plan_capped_amount
            capped_amount = get_plan_capped_amount(plan.slug)

            shopify_result = await ShopifyBillingService.create_app_subscription(
                store_id=store_id,
                plan_name=plan.name,
                plan_slug=plan.slug,
                base_price=float(plan.price_monthly),
                capped_amount=capped_amount,
                terms=f"{plan.name} plan - {plan.revenue_share_percentage}% revenue share on recovered orders. Monthly maximum charge ${capped_amount:.0f}.",
                trial_days=0,
                return_url=resubscribe_return_url
            )

            raw_sub_id = ShopifyBillingService._strip_app_subscription_gid_prefix(str(shopify_result.get("subscription_id")))
            raw_charge_id = ShopifyBillingService._strip_app_subscription_gid_prefix(str(shopify_result.get("charge_id")))

            def _update_shopify_ids():
                with Session(engine) as session:
                    sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                    if sub:
                        sub.shopify_subscription_id = raw_sub_id
                        sub.shopify_recurring_charge_id = raw_charge_id
                        session.commit()
                    BillingService.invalidate_store_cache(store_id)

            await run_in_threadpool(_update_shopify_ids)

            shopify_billing_info = {
                "confirmation_url": shopify_result.get("confirmation_url"),
                "subscription_id": shopify_result.get("subscription_id"),
                "charge_id": shopify_result.get("charge_id"),
                "requires_confirmation": True
            }
        except Exception as e:
            logger.error(f"Failed to create Shopify AppSubscription: {e}")

            def _mark_subscription_failed():
                with Session(engine) as session:
                    sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                    if sub:
                        sub.status = "failed"
                        session.commit()

            await run_in_threadpool(_mark_subscription_failed)

        def _refresh_subscription():
            with Session(engine) as session:
                sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                if sub:
                    session.refresh(sub)
                    session.expunge(sub)
                return sub

        subscription = await run_in_threadpool(_refresh_subscription)
        return subscription, shopify_billing_info

    @staticmethod
    async def get_subscription_by_store(store_id: UUID, active_only: bool = False) -> Optional[Subscription]:
        """Get a subscription by store ID"""
        def _sync():
            with Session(engine) as session:
                query = session.query(Subscription).filter(
                    Subscription.store_id == store_id
                )
                if active_only:
                    query = query.filter(
                        Subscription.status.in_(["active", "pausing", "pending_cancellation", "pending", "trialing"])
                    )
                return query.first()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_active_subscription_by_store(store_id: UUID) -> Optional[Subscription]:
        return await BillingService.get_subscription_by_store(store_id, active_only=True)

    @staticmethod
    async def _get_store_by_id(store_id: UUID) -> Optional[Store]:
        """Get a store by ID"""
        def _sync():
            with Session(engine) as session:
                return session.query(Store).filter(Store.id == store_id).first()
        return await run_in_threadpool(_sync)

    @staticmethod
    async def _sync_subscription_to_active(subscription_id: UUID, store_id: UUID):
        """Sync a pending/failed subscription to active status (when Shopify confirms it's active)."""
        def _sync():
            with Session(engine) as session:
                sub = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                if sub and sub.status in ["pending", "failed"]:
                    sub.status = "active"
                    sub.cancelled_at = None
                    sub.updated_at = datetime.now(timezone.utc)
                    session.commit()
                    logger.info(f"Synced subscription {subscription_id} to active for store {store_id}")
                store = session.query(Store).filter(Store.id == store_id).first()
                if store and store.paused:
                    store.paused = False
                    session.commit()
                    logger.info(f"Unpaused store {store_id} after subscription sync to active")
        await run_in_threadpool(_sync)
        BillingService.invalidate_store_cache(store_id)

    @staticmethod
    async def _sync_subscription_status(subscription_id: UUID, store_id: UUID, target_status: str):
        """Sync subscription status to match Shopify status."""
        def _sync():
            with Session(engine) as session:
                sub = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                if sub and sub.status != target_status:
                    old_status = sub.status
                    sub.status = target_status
                    sub.updated_at = datetime.now(timezone.utc)
                    if target_status == "frozen":
                        store = session.query(Store).filter(Store.id == store_id).first()
                        if store and not store.paused:
                            store.paused = True
                    session.commit()
                    logger.info(f"Synced subscription {subscription_id} status from {old_status} to {target_status} for store {store_id}")
        await run_in_threadpool(_sync)
        BillingService.invalidate_store_cache(store_id)

    @staticmethod
    async def _cancel_subscription_for_resubscription(subscription_id: UUID, store_id: UUID, shopify_status: Optional[str] = None):
        """Mark a subscription as cancelled locally to allow re-subscription during onboarding.

        This is called when Shopify reports the subscription as PENDING/EXPIRED/DECLINED.
        No Shopify cancellation is needed because:
        - PENDING: never approved, will expire on its own
        - EXPIRED: already dead on Shopify
        - DECLINED: already dead on Shopify
        - FROZEN: still valid, handled separately (sync to active, not cancelled)
        
        We only update the local DB so BillingService.create_subscription can proceed.
        """
        logger.info(f"Shopify subscription status is {shopify_status} for store {store_id} - updating local DB only to allow re-subscription")

        def _sync():
            with Session(engine) as session:
                sub = session.query(Subscription).filter(
                    Subscription.id == subscription_id
                ).first()
                if sub:
                    sub.status = "cancelled"
                    sub.cancelled_at = datetime.now(timezone.utc)
                    sub.updated_at = datetime.now(timezone.utc)
                    sub.shopify_subscription_id = None
                    sub.shopify_recurring_charge_id = None
                    session.commit()
                    logger.info(f"Marked subscription {subscription_id} as cancelled for store {store_id} to allow re-subscription")
        await run_in_threadpool(_sync)
        BillingService.invalidate_store_cache(store_id)

    @staticmethod
    async def update_subscription_plan(store_id: UUID, new_plan_id: UUID, return_url: Optional[str] = None) -> Dict[str, Any]:
        """Update a subscription's plan with proper Shopify billing flow."""
        def _get_subscription_and_plans():
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pending", "paused"])
                ).first()

                if not subscription:
                    return None, None, None, None

                current_plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
                new_plan = session.query(Plan).filter(Plan.id == new_plan_id).first()
                store = session.query(Store).filter(Store.id == store_id).first()

                if subscription:
                    session.expunge(subscription)
                if current_plan:
                    session.expunge(current_plan)
                if new_plan:
                    session.expunge(new_plan)
                if store:
                    session.expunge(store)

                return subscription, current_plan, new_plan, store

        subscription, current_plan, new_plan, store = await run_in_threadpool(_get_subscription_and_plans)

        if not subscription:
            return {"action": "error", "message": "No active subscription found", "confirmation_url": None}
        if not current_plan or not new_plan:
            return {"action": "error", "message": "Plan not found", "confirmation_url": None}
        if not store:
            return {"action": "error", "message": "Store not found", "confirmation_url": None}

        shop_domain = store.myshopify_domain or store.domain
        is_upgrade = new_plan.price_monthly > current_plan.price_monthly
        is_downgrade = new_plan.price_monthly < current_plan.price_monthly

        from app.services.shopify_token_service import ShopifyTokenService
        valid_token = await ShopifyTokenService.get_valid_access_token(store_id)

        from app.core.billing_constants import get_plan_capped_amount

        try:
            if is_upgrade:
                capped_amount = get_plan_capped_amount(new_plan.slug)

                shopify_result = await ShopifyBillingService.update_app_subscription_plan(
                    store_id=store_id,
                    store_domain=shop_domain,
                    access_token=valid_token,
                    current_subscription_id=subscription.shopify_subscription_id,
                    new_plan_name=new_plan.name,
                    new_plan_slug=new_plan.slug,
                    new_base_price=new_plan.price_monthly,
                    revenue_share_percentage=new_plan.revenue_share_percentage,
                    return_url=return_url or f"https://{shop_domain}/admin/apps/yona-marketing/billing",
                    replacement_behavior="STANDARD",
                    capped_amount=capped_amount
                )

                logger.debug(
                    f"[PLAN_UPGRADE] Free tier update deferred to callback handler "
                    f"for store {store_id}, plan {new_plan.slug}"
                )

                return {
                    "action": "immediate",
                    "message": f"Upgrade to {new_plan.name} will take effect immediately after confirmation",
                    "confirmation_url": shopify_result.get("confirmation_url"),
                    "shopify_subscription_id": shopify_result.get("subscription_id"),
                    "is_upgrade": True
                }

            elif is_downgrade:
                from app.services.shopify_billing_service import get_billing_callback_url
                callback_url = get_billing_callback_url()
                downgrade_return_url = return_url or f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=downgrade&store_id={store_id}"
                capped_amount = get_plan_capped_amount(new_plan.slug)

                shopify_result = await ShopifyBillingService.update_app_subscription_plan(
                    store_id=store_id,
                    store_domain=shop_domain,
                    access_token=valid_token,
                    current_subscription_id=subscription.shopify_subscription_id,
                    new_plan_name=new_plan.name,
                    new_plan_slug=new_plan.slug,
                    new_base_price=new_plan.price_monthly,
                    revenue_share_percentage=new_plan.revenue_share_percentage,
                    return_url=downgrade_return_url,
                    replacement_behavior="APPLY_IMMEDIATELY",
                    capped_amount=capped_amount
                )

                def _mark_pending_downgrade():
                    with Session(engine) as session:
                        sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                        if sub:
                            sub.pending_downgrade = True
                            sub.pending_downgrade_plan_id = new_plan_id
                            sub.pending_downgrade_created_at = datetime.now(timezone.utc)
                            sub.updated_at = datetime.now(timezone.utc)
                            session.commit()
                            session.refresh(sub)
                            session.expunge(sub)
                            BillingService.invalidate_store_cache(store_id)
                        return sub

                await run_in_threadpool(_mark_pending_downgrade)

                return {
                    "action": "immediate",
                    "message": f"Downgrade to {new_plan.name} will take effect immediately after confirmation.",
                    "confirmation_url": shopify_result.get("confirmation_url"),
                    "is_downgrade": True
                }
            else:
                return {"action": "none", "message": "Already on this plan", "confirmation_url": None}

        except Exception as e:
            logger.error(f"Failed to update subscription plan: {e}")
            return {"action": "error", "message": f"Failed to update plan: {str(e)}", "confirmation_url": None}

    @staticmethod
    async def cancel_scheduled_plan_change(store_id: UUID, return_url: Optional[str] = None) -> Dict[str, Any]:
        def _get_subscription():
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pausing", "paused"])
                ).first()
                if subscription:
                    session.expunge(subscription)
                return subscription

        subscription = await run_in_threadpool(_get_subscription)

        if not subscription:
            return {"success": False, "message": "No active subscription found"}

        if subscription.pending_downgrade and not subscription.scheduled_plan_id:
            def _clear_pending():
                with Session(engine) as session:
                    sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                    if sub:
                        sub.pending_downgrade = False
                        sub.pending_downgrade_plan_id = None
                        sub.pending_downgrade_created_at = None
                        sub.updated_at = datetime.now(timezone.utc)
                        session.commit()
                        BillingService.invalidate_store_cache(store_id)
            await run_in_threadpool(_clear_pending)
            return {
                "success": True,
                "message": "Pending downgrade cancelled."
            }

        if not subscription.scheduled_plan_id:
            return {"success": False, "message": "No scheduled plan change to cancel"}

        def _get_subscription_and_plan():
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pausing", "paused"])
                ).first()

                if not subscription:
                    return None, None, None

                current_plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
                store = session.query(Store).filter(Store.id == store_id).first()

                if subscription:
                    session.expunge(subscription)
                if current_plan:
                    session.expunge(current_plan)
                if store:
                    session.expunge(store)

                return subscription, current_plan, store

        subscription, current_plan, store = await run_in_threadpool(_get_subscription_and_plan)

        if not current_plan:
            return {"success": False, "message": "Current plan not found"}
        if not store:
            return {"success": False, "message": "Store not found"}

        shop_domain = store.myshopify_domain or store.domain
        cancelled_plan_id = subscription.scheduled_plan_id

        try:
            from app.services.shopify_billing_service import get_billing_callback_url
            callback_url = get_billing_callback_url()
            cancel_return_url = return_url or f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=cancel_pending&store_id={store_id}"
            capped_amount = get_plan_capped_amount(current_plan.slug)

            shopify_result = await ShopifyBillingService.update_app_subscription_plan(
                store_id=store_id,
                store_domain=shop_domain,
                access_token=valid_token,
                current_subscription_id=subscription.shopify_subscription_id,
                new_plan_name=current_plan.name,
                new_plan_slug=current_plan.slug,
                new_base_price=current_plan.price_monthly,
                revenue_share_percentage=current_plan.revenue_share_percentage,
                return_url=cancel_return_url,
                replacement_behavior="APPLY_IMMEDIATELY",
                capped_amount=capped_amount
            )

            def _mark_pending_cancellation():
                with Session(engine) as session:
                    sub = session.query(Subscription).filter(Subscription.id == subscription.id).first()
                    if sub:
                        sub.pending_cancellation = True
                        sub.pending_cancellation_created_at = datetime.now(timezone.utc)
                        sub.updated_at = datetime.now(timezone.utc)
                        session.commit()
                        BillingService.invalidate_store_cache(store_id)

            await run_in_threadpool(_mark_pending_cancellation)

            return {
                "success": True,
                "message": "Scheduled plan change cancellation requested. Merchant must approve in Shopify to confirm.",
                "cancelled_plan_id": cancelled_plan_id,
                "confirmation_url": shopify_result.get("confirmation_url"),
                "current_plan_name": current_plan.name
            }

        except Exception as e:
            logger.error(f"Failed to cancel scheduled plan change for store {store_id}: {e}")
            return {"success": False, "message": f"Failed to cancel scheduled change: {str(e)}"}

    @staticmethod
    async def get_pending_plan_change(store_id: UUID) -> Optional[Dict[str, Any]]:
        def _sync():
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status.in_(["active", "pausing", "paused"])
                ).first()

                if not subscription:
                    return None

                if subscription.pending_downgrade:
                    if subscription.plan_id == subscription.pending_downgrade_plan_id:
                        logger.warning(f"[SAFETY] Clearing stale pending_downgrade flags for store {store_id}")
                        subscription.pending_downgrade = False
                        subscription.pending_downgrade_plan_id = None
                        subscription.pending_downgrade_created_at = None
                        session.commit()
                        return None

                    pending_plan = session.query(Plan).filter(
                        Plan.id == subscription.pending_downgrade_plan_id
                    ).first()

                    if pending_plan:
                        return {
                            "type": "downgrade",
                            "from_plan_id": str(subscription.plan_id),
                            "to_plan_id": str(subscription.pending_downgrade_plan_id),
                            "to_plan_name": pending_plan.name,
                            "downgrade_pending": True,
                            "downgrade_message": "Downgrade pending approval in Shopify"
                        }

                if subscription.scheduled_plan_id:
                    scheduled_plan = session.query(Plan).filter(
                        Plan.id == subscription.scheduled_plan_id
                    ).first()
                    if scheduled_plan:
                        now = datetime.now(timezone.utc)
                        scheduled_date = subscription.scheduled_change_date
                        if scheduled_date and scheduled_date.tzinfo is None:
                            scheduled_date = scheduled_date.replace(tzinfo=timezone.utc)
                        days_remaining = (scheduled_date - now).days if scheduled_date else 0

                        return {
                            "type": "downgrade",
                            "from_plan_id": str(subscription.plan_id),
                            "to_plan_id": str(subscription.scheduled_plan_id),
                            "to_plan_name": scheduled_plan.name,
                            "effective_date": scheduled_date.isoformat() if scheduled_date else None,
                            "days_remaining": max(0, days_remaining),
                            "can_cancel": not subscription.pending_cancellation
                        }

                return None

        try:
            return await run_in_threadpool(_sync)
        except Exception as e:
            logger.error(f"Exception in get_pending_plan_change: {e}", exc_info=True)
            return None

    @staticmethod
    async def get_monthly_recovered_revenue(store_id: UUID) -> float:
        """Get total recovered revenue for the current month"""
        def _sync():
            with Session(engine) as session:
                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status == 'active'
                ).first()

                if subscription:
                    period_start = subscription.current_period_start
                    period_end = subscription.current_period_end
                else:
                    cancelled_sub = session.query(Subscription).filter(
                        Subscription.store_id == store_id,
                        Subscription.status.in_(['cancelled', 'paused', 'expired'])
                    ).order_by(Subscription.current_period_end.desc()).first()

                    if cancelled_sub and cancelled_sub.current_period_start and cancelled_sub.current_period_end:
                        period_start = cancelled_sub.current_period_start
                        period_end = cancelled_sub.current_period_end
                    else:
                        now = datetime.now(timezone.utc)
                        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                        period_end = (period_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)

                result = session.query(func.coalesce(
                    func.sum(BillingEvent.revenue_amount), 0
                )).filter(
                    BillingEvent.store_id == store_id,
                    BillingEvent.billing_status == "charged",
                    BillingEvent.created_at >= period_start,
                    BillingEvent.created_at <= period_end
                ).scalar()

                return float(result) if result else 0.0

        return await run_in_threadpool(_sync)

    @staticmethod
    async def get_monthly_recovered_revenue_fast(store_id: UUID) -> float:
        """Get total recovered revenue using pre-aggregated daily metrics."""
        from app.services.metrics_aggregation_service import MetricsAggregationService, get_store_local_date, utc_to_store_date, _get_store_timezone

        def _get_period():
            with Session(engine) as session:
                store_tz_name = _get_store_timezone(store_id, session)
                store_today = get_store_local_date(store_id, session)

                subscription = session.query(Subscription).filter(
                    Subscription.store_id == store_id,
                    Subscription.status == 'active'
                ).first()

                if subscription:
                    period_start = utc_to_store_date(subscription.current_period_start, store_tz_name) if subscription.current_period_start else store_today.replace(day=1)
                    period_end = utc_to_store_date(subscription.current_period_end, store_tz_name) if subscription.current_period_end else store_today
                else:
                    cancelled_sub = session.query(Subscription).filter(
                        Subscription.store_id == store_id,
                        Subscription.status.in_(['cancelled', 'paused', 'expired'])
                    ).order_by(Subscription.current_period_end.desc()).first()

                    if cancelled_sub and cancelled_sub.current_period_start and cancelled_sub.current_period_end:
                        period_start = utc_to_store_date(cancelled_sub.current_period_start, store_tz_name)
                        period_end = utc_to_store_date(cancelled_sub.current_period_end, store_tz_name)
                    else:
                        period_start = store_today.replace(day=1)
                        period_end = store_today
                return period_start, period_end

        period_start, period_end = await run_in_threadpool(_get_period)

        try:
            metrics = MetricsAggregationService.get_aggregated_metrics(
                store_id=store_id,
                start_date=period_start,
                end_date=period_end
            )
            return float(metrics.get('revenue_attributed', 0.0))
        except Exception as e:
            logger.warning(f"Failed to get fast revenue metrics for {store_id}: {e}")
            return await BillingService.get_monthly_recovered_revenue(store_id)

    @staticmethod
    async def get_subscription_by_store_cached(store_id: UUID) -> Optional[Subscription]:
        """Get subscription with caching."""
        cache_key = f"subscription:{store_id}"
        cached = billing_cache.get(cache_key)
        if cached is not None:
            return cached

        subscription = await BillingService.get_subscription_by_store(store_id)
        billing_cache.set(cache_key, subscription, ttl_seconds=60)
        return subscription

    @staticmethod
    async def get_plan_cached(plan_id: UUID) -> Optional[Plan]:
        """Get plan with caching."""
        cache_key = f"plan:{plan_id}"
        cached = billing_cache.get(cache_key)
        if cached is not None:
            return cached

        plan = await BillingService.get_plan(plan_id)
        billing_cache.set(cache_key, plan, ttl_seconds=300)
        return plan

    @staticmethod
    async def get_plan_by_slug_cached(slug: str) -> Optional[Plan]:
        """Get plan by slug with caching."""
        cache_key = f"plan_slug:{slug}"
        cached = billing_cache.get(cache_key)
        if cached is not None:
            return cached

        plan = await BillingService.get_plan_by_slug(slug)
        billing_cache.set(cache_key, plan, ttl_seconds=300)
        return plan

    @staticmethod
    def invalidate_store_cache(store_id: UUID):
        """Invalidate all cached data for a store."""
        billing_cache.invalidate(f":{store_id}")
        from app.services.cost_control_service import invalidate_feature_cache
        invalidate_feature_cache(store_id)
        logger.debug(f"Invalidated cache for store {store_id}")

    @staticmethod
    async def get_store_billing_info(store_id: UUID) -> Dict[str, Any]:
        """Get comprehensive billing info for a store"""
        subscription = await BillingService.get_subscription_by_store(store_id)

        if not subscription:
            return {
                "subscription": None,
                "plan": None,
                "current_period": None,
                "usage": {
                    "emails_sent": 0,
                    "recovered_revenue": 0.0
                }
            }

        plan = await BillingService.get_plan(subscription.plan_id)
        recovered_revenue = await BillingService.get_monthly_recovered_revenue(store_id)

        return {
            "subscription": subscription,
            "plan": plan,
            "current_period": {
                "start": subscription.current_period_start,
                "end": subscription.current_period_end
            },
            "usage": {
                "recovered_revenue": recovered_revenue
            }
        }

    @staticmethod
    async def calculate_store_plan(store_id: UUID) -> str:
        """Calculate which plan a store should be on based on usage"""
        recovered_revenue = await BillingService.get_monthly_recovered_revenue(store_id)

        if recovered_revenue > 10000:
            return "growth"
        return "starter"

    @staticmethod
    def sync_tenant_plan(store_id: UUID, new_plan_slug: str, session: Session = None) -> None:
        from sqlalchemy import text as sa_text

        def _sync(s: Session):
            result = s.execute(
                sa_text("SELECT tenant_id FROM stores WHERE id = :store_id"),
                {"store_id": str(store_id)}
            ).fetchone()
            if result and result[0]:
                tenant_id = str(result[0])
                tenant_result = s.execute(
                    sa_text("SELECT plan FROM tenants WHERE id = :tenant_id"),
                    {"tenant_id": tenant_id}
                ).fetchone()
                if tenant_result and tenant_result[0] != new_plan_slug:
                    old_plan = tenant_result[0]
                    s.execute(
                        sa_text("UPDATE tenants SET plan = :plan WHERE id = :tenant_id"),
                        {"plan": new_plan_slug, "tenant_id": tenant_id}
                    )
                    logger.info(f"Synced tenant {tenant_id} plan: '{old_plan}' -> '{new_plan_slug}'")

        if session:
            _sync(session)
        else:
            with Session(engine) as new_session:
                _sync(new_session)
                new_session.commit()

    @staticmethod
    async def record_billing_event(
        store_id: UUID,
        tenant_id: UUID,
        revenue_amount: float,
        fee_percentage: float,
        plan_type: str = "starter",
        plan_id: Optional[UUID] = None,
        order_id: Optional[UUID] = None,
        message_id: Optional[UUID] = None
    ) -> BillingEvent:
        """Record a billing event for revenue attribution"""
        def _sync():
            with Session(engine) as session:
                resolved_plan_type = plan_type
                if plan_id:
                    plan = session.query(Plan).filter(Plan.id == plan_id).first()
                    if plan:
                        resolved_plan_type = plan.slug

                calculated_fee = revenue_amount * (fee_percentage / 100)

                event = BillingEvent(
                    tenant_id=tenant_id,
                    store_id=store_id,
                    order_id=order_id,
                    message_id=message_id,
                    revenue_amount=revenue_amount,
                    fee_percentage=fee_percentage,
                    calculated_fee=calculated_fee,
                    plan_type=resolved_plan_type,
                    plan_id=plan_id,
                    billing_status="pending"
                )
                session.add(event)
                session.commit()
                session.refresh(event)
                session.expunge(event)
                return event

        return await run_in_threadpool(_sync)
