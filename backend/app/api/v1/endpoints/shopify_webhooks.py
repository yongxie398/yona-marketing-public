"""
Shopify Webhook Handlers

Handles webhooks from Shopify for subscription events:
- APP_SUBSCRIPTIONS_UPDATE: Subscription created, updated, or cancelled
- APP_PURCHASES_ONE_TIME_UPDATE: One-time purchases
- SHOP_UPDATE: Shop plan changes

Reference: https://shopify.dev/docs/apps/webhooks

IMPORTANT NOTE ON SHOPIFY API LIMITATIONS:
-------------------------------------------
The Shopify Billing API has significant limitations regarding billing data:

1. Actual Billed Amounts: The API does NOT expose the actual invoice amount
   charged to merchants. The API only provides:
   - cappedAmount: Maximum allowed charge (ceiling)
   - balanceUsed: Usage charges created (not actual billed amount)
   - balanceRemaining: Calculated as cappedAmount - balanceUsed

2. Plan Change Detection: When a merchant changes plans, Shopify creates a
   NEW subscription with a new ID. The webhook payload does not explicitly
   indicate this is a plan change - we must detect it by:
   - New subscription ID for existing store
   - Active status on new subscription while old one is cancelled

3. Webhook Timing: Webhooks may arrive out of order or with stale data.
   We use Shopify's updated_at timestamp for idempotency checks.

4. Cancellation vs Pause: Shopify sends 'cancelled' status for both actual
   cancellations and pause operations. We distinguish by checking our local
   subscription.status (pausing -> paused conversion).
"""
import logging
import hmac
import hashlib
import json
import base64
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Request, HTTPException, Header, BackgroundTasks
from fastapi.responses import Response, JSONResponse
from starlette.requests import ClientDisconnect
from sqlalchemy.orm import Session

from app.db import engine
from app.models.billing import Subscription
from app.models.store_sqlalchemy import Store
from app.core.config import settings
from app.services.subscription_management_service import SubscriptionManagementService
from app.services.subscription_sync_service import SubscriptionSyncService

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory fallback for processed webhook IDs (used when Redis is unavailable)
_processed_webhook_ids: Dict[str, datetime] = {}
_IDEMPOTENCY_TTL_SECONDS = 86400  # 24 hours
_IDEMPOTENCY_PREFIX = "webhook:processed:"


def _get_redis_client():
    """Get Redis client for idempotency checks"""
    try:
        from app.core.redis import get_sync_redis
        shared = get_sync_redis()
        if shared:
            return shared
    except Exception:
        pass

    try:
        import redis as redis_lib
        import os
        redis_url = os.getenv("REDIS_URL")
        if redis_url:
            return redis_lib.from_url(redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5, max_connections=2)
    except Exception:
        pass
    return None


def _is_webhook_processed(webhook_id: str) -> bool:
    """Check if a webhook has already been processed (idempotency check)"""
    if not webhook_id:
        return False

    r = _get_redis_client()
    if r:
        try:
            key = f"{_IDEMPOTENCY_PREFIX}{webhook_id}"
            return bool(r.exists(key))
        except Exception:
            pass

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    expired = [wid for wid, timestamp in _processed_webhook_ids.items() if timestamp < cutoff]
    for wid in expired:
        del _processed_webhook_ids[wid]

    return webhook_id in _processed_webhook_ids


def _mark_webhook_processed(webhook_id: str):
    """Mark a webhook as processed"""
    if not webhook_id:
        return

    r = _get_redis_client()
    if r:
        try:
            key = f"{_IDEMPOTENCY_PREFIX}{webhook_id}"
            r.setex(key, _IDEMPOTENCY_TTL_SECONDS, "1")
            return
        except Exception:
            pass

    _processed_webhook_ids[webhook_id] = datetime.now(timezone.utc)


async def _schedule_webhook_retry(payload: Dict[str, Any], shop_domain: str, webhook_topic: str = "app_subscriptions/update", delay_seconds: int = 30):
    """Schedule a webhook for retry processing using the database-backed queue"""
    try:
        from app.db import engine as db_engine
        from sqlalchemy import text as sql_text
        import json as json_mod
        from datetime import datetime as dt, timezone as tz, timedelta as td

        with Session(db_engine) as session:
            retry_after = dt.now(tz.utc) + td(seconds=delay_seconds)
            session.execute(
                sql_text("""
                    INSERT INTO pending_webhooks 
                    (shop_domain, webhook_topic, payload, status, attempts, max_attempts, retry_after)
                    VALUES (:shop_domain, :webhook_topic, :payload, 'pending', 0, 5, :retry_after)
                """),
                {
                    "shop_domain": shop_domain,
                    "webhook_topic": webhook_topic,
                    "payload": json_mod.dumps(payload, default=str),
                    "retry_after": retry_after
                }
            )
            session.commit()
            logger.info(f"Webhook scheduled for retry in {delay_seconds} seconds (database-backed)")
    except Exception as e:
        logger.error(f"Failed to schedule webhook retry in database: {e}")
        logger.info(f"Falling back - webhook for {shop_domain} will need manual retry")


def verify_shopify_webhook(payload: bytes, hmac_header: str, secret: str) -> bool:
    """
    Verify Shopify webhook signature.

    Shopify sends webhooks with an X-Shopify-Hmac-SHA256 header (base64 encoded).
    We verify this to ensure the webhook came from Shopify.
    """
    if not hmac_header or not secret:
        logger.warning("Missing HMAC header or secret")
        return False

    # Calculate expected HMAC (base64 encoded, not hex!)
    expected_hmac = base64.b64encode(
        hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).digest()
    ).decode('utf-8')

    # Compare using constant-time comparison to prevent timing attacks
    return hmac.compare_digest(expected_hmac, hmac_header)


async def get_store_by_domain(shop_domain: str) -> Optional[Store]:
    """Get store by Shopify domain"""
    with Session(engine) as session:
        return session.query(Store).filter(Store.domain == shop_domain).first()


async def handle_subscription_update(payload: Dict[str, Any], shop_domain: str) -> Dict[str, Any]:
    """
    Handle APP_SUBSCRIPTIONS_UPDATE webhook.

    This fires when:
    - Subscription is created (after merchant approves)
    - Subscription is updated (plan change)
    - Subscription is cancelled

    Uses SubscriptionManagementService for plan changes and
    SubscriptionSyncService for state transitions.
    """
    subscription_data = payload.get("app_subscription", {})

    shopify_subscription_id = SubscriptionSyncService.extract_shopify_subscription_id(subscription_data)
    status = subscription_data.get("status", "").lower()
    name = subscription_data.get("name", "")

    logger.info(f"[WEBHOOK] Processing subscription update for {shop_domain}")
    logger.info(f"[WEBHOOK] Subscription ID: {shopify_subscription_id}, Status: {status}")
    logger.info(f"[WEBHOOK] Full subscription_data payload: {subscription_data}")
    logger.info(f"[WEBHOOK] Payload keys: {list(subscription_data.keys()) if subscription_data else 'None'}")

    with Session(engine) as session:
        # 1. Get store
        store = session.query(Store).filter(Store.domain == shop_domain).first()
        if not store:
            logger.error(f"[WEBHOOK] Store not found for domain: {shop_domain}, scheduling retry")
            await _schedule_webhook_retry(payload, shop_domain, delay_seconds=30)
            return {"success": False, "error": "Store not found, scheduled for retry"}

        if getattr(store, 'status', None) == "uninstalled":
            logger.info(f"[WEBHOOK] Store {store.id} is uninstalled, skipping subscription reactivation")
            subscription = session.query(Subscription).filter(
                Subscription.shopify_subscription_id == shopify_subscription_id
            ).first()
            if subscription and hasattr(subscription, 'shopify_status'):
                subscription.shopify_status = status.upper()
                session.commit()
            return {"success": True, "action": "skipped_uninstalled_store"}

        # 2. Find subscription by Shopify ID
        subscription = session.query(Subscription).filter(
            Subscription.shopify_subscription_id == shopify_subscription_id
        ).first()

        # 3. Handle plan change (new subscription ID for existing store)
        if not subscription and status == "active":
            existing_subscription = session.query(Subscription).filter(
                Subscription.store_id == store.id,
                Subscription.status.in_(["pending", "active", "pausing", "paused"])
            ).first()

            # If not found, check for recently cancelled subscription (plan change scenario)
            # This handles the case where CANCELLED webhook arrives before ACTIVE webhook
            if not existing_subscription:
                cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=5)
                existing_subscription = session.query(Subscription).filter(
                    Subscription.store_id == store.id,
                    Subscription.status == "cancelled",
                    Subscription.cancelled_at >= cutoff_time
                ).order_by(Subscription.cancelled_at.desc()).first()
                if existing_subscription:
                    logger.info(f"[WEBHOOK] Found recently cancelled subscription for plan change: {existing_subscription.id}")

            if existing_subscription:
                logger.info(f"[WEBHOOK] Plan change detected: New Shopify subscription {shopify_subscription_id}")
                logger.info(f"[WEBHOOK] Plan change details: store_id={store.id}, old_subscription_id={existing_subscription.id}, old_shopify_id={existing_subscription.shopify_subscription_id}")
                logger.debug(f"[WEBHOOK] New subscription data from Shopify: {subscription_data}")
                subscription = await SubscriptionManagementService.handle_plan_change(
                    predecessor=existing_subscription,
                    new_shopify_data=subscription_data,
                    store=store,
                    session=session
                )
                session.flush()

        if not subscription:
            logger.error(f"[WEBHOOK] Subscription not found for Shopify ID: {shopify_subscription_id}")
            return {"success": False, "error": "Subscription not found"}

        # 4. Handle special pause case (cancelled webhook for pausing/paused status)
        if status == "cancelled" and subscription.status == "pausing":
            # If a downgrade is in progress, don't convert to pause.
            # Shopify cancels the old subscription during a plan change, which is expected.
            if getattr(subscription, "pending_downgrade", False):
                logger.info(f"[WEBHOOK] Downgrade in progress, ignoring pausing->cancelled for subscription {subscription.id}")
                subscription.shopify_status = "CANCELLED"
                session.commit()
                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(store.id)
                return {"success": True, "action": "downgrade_in_progress"}
            logger.info(f"[WEBHOOK] Converting cancellation to pause for subscription {subscription.id}")
            logger.debug(f"[WEBHOOK] Pause conversion payload: {subscription_data}")
            subscription.status = "paused"
            session.commit()
            from app.services.billing_service import BillingService
            BillingService.invalidate_store_cache(store.id)
            return {"success": True, "action": "converted_to_pause"}

        # 4b. Handle pause case when status is already 'paused' but webhook says 'cancelled'
        # This happens when the cancellation_service sets status to 'paused' before webhook arrives
        if status == "cancelled" and subscription.status == "paused":
            logger.info(f"[WEBHOOK] Subscription {subscription.id} is paused, ignoring cancelled webhook")
            logger.debug(f"[WEBHOOK] Pause preservation payload: {subscription_data}")
            # Update shopify_status to reflect Shopify's state but keep our status as 'paused'
            subscription.shopify_status = "CANCELLED"
            session.commit()
            from app.services.billing_service import BillingService
            BillingService.invalidate_store_cache(store.id)
            return {"success": True, "action": "preserved_pause"}

        # 4c. Handle cancelled status - Fallback mechanism for data consistency
        # If Shopify reports cancelled but our database doesn't reflect it, update now
        if status == "cancelled":
            if getattr(subscription, 'pending_downgrade', False):
                logger.info(f"[WEBHOOK] Downgrade in progress, ignoring CANCELLED webhook for subscription {subscription.id}")
                subscription.shopify_status = "CANCELLED"
                session.commit()
                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(store.id)
                return {"success": True, "action": "downgrade_in_progress"}

            # Fallback: If database wasn't updated by API call, update it now
            if subscription.status != "cancelled":
                logger.info(f"[WEBHOOK] Fallback: Syncing cancelled status for subscription {subscription.id}")
                subscription.status = "cancelled"
                if not subscription.cancelled_at:
                    subscription.cancelled_at = datetime.now(timezone.utc)
                logger.info(f"[WEBHOOK] Subscription {subscription.id} status updated to cancelled")

            # Always pause store for cancelled subscription (immediate effect)
            if not store.paused:
                store.paused = True
                logger.info(f"[WEBHOOK] Store {store.id} paused due to cancelled subscription")

        # 5. Sync subscription state from Shopify
        # CRITICAL: Shopify webhook payload may not include current_period_start/end
        # We must derive them from available fields to ensure billing cycle alignment
        current_period_start = subscription_data.get("current_period_start")
        current_period_end = subscription_data.get("current_period_end")
        
        # If period dates are missing, derive them from webhook data
        if not current_period_start:
            if current_period_end:
                try:
                    end_dt = datetime.fromisoformat(current_period_end.replace('Z', '+00:00'))
                    interval = subscription_data.get("interval", "every_30_days")
                    if interval == "every_30_days":
                        start_dt = end_dt - timedelta(days=30)
                    elif interval == "annual":
                        start_dt = end_dt - timedelta(days=365)
                    else:
                        start_dt = end_dt - timedelta(days=30)
                    current_period_start = start_dt.isoformat()
                    logger.info(f"[WEBHOOK] Calculated current_period_start from current_period_end: {current_period_start}")
                except (ValueError, AttributeError) as e:
                    logger.warning(f"[WEBHOOK] Could not calculate current_period_start from current_period_end: {e}")
            if not current_period_start:
                created_at = subscription_data.get("created_at")
                if created_at:
                    try:
                        created_dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                        current_period_start = created_dt.isoformat()
                        logger.info(f"[WEBHOOK] Derived current_period_start from created_at: {current_period_start}")
                    except (ValueError, AttributeError) as e:
                        logger.warning(f"[WEBHOOK] Could not parse created_at '{created_at}': {e}")
        
        if not current_period_end and current_period_start:
            # Calculate period end from interval
            interval = subscription_data.get("interval", "every_30_days")
            try:
                start_dt = datetime.fromisoformat(current_period_start.replace('Z', '+00:00'))
                if interval == "every_30_days":
                    end_dt = start_dt + timedelta(days=30)
                elif interval == "annual":
                    end_dt = start_dt + timedelta(days=365)
                else:
                    # Default to 30 days for unknown intervals
                    end_dt = start_dt + timedelta(days=30)
                    logger.warning(f"[WEBHOOK] Unknown interval '{interval}', defaulting to 30 days")
                current_period_end = end_dt.isoformat()
                logger.info(f"[WEBHOOK] Calculated current_period_end from interval '{interval}': {current_period_end}")
            except (ValueError, AttributeError) as e:
                logger.warning(f"[WEBHOOK] Could not calculate current_period_end: {e}")
        
        shopify_data = {
            "id": shopify_subscription_id,
            "status": status,
            "name": name,
            "updated_at": subscription_data.get("updated_at"),
            "current_period_start": current_period_start,
            "current_period_end": current_period_end,
            "line_items": subscription_data.get("line_items", []),
            "capped_amount": subscription_data.get("capped_amount"),
        }

        logger.debug(f"[WEBHOOK] Prepared shopify_data for sync: {shopify_data}")
        logger.info(f"[WEBHOOK] Syncing subscription {subscription.id} from webhook - period_start={shopify_data.get('current_period_start')}, period_end={shopify_data.get('current_period_end')}")

        await SubscriptionSyncService.sync_from_shopify(
            subscription=subscription,
            shopify_data=shopify_data,
            source="webhook",
            session=session
        )

        # Clear pause fields if subscription is now active
        # This handles the resume case where a new Shopify subscription was created
        # and the webhook went through the handle_plan_change path instead of normal sync
        if subscription.status == "active" and (subscription.pause_start or subscription.pause_end):
            logger.info(f"[WEBHOOK] Clearing pause fields for active subscription {subscription.id}")
            subscription.pause_start = None
            subscription.pause_end = None
            session.commit()

        # 6. Handle pending cancellation (merchant approved cancellation)
        if subscription.pending_cancellation and status == "active":
            logger.info(f"[WEBHOOK] Processing pending cancellation for subscription {subscription.id}")
            logger.debug(f"[WEBHOOK] Pending cancellation payload: {subscription_data}")
            subscription.scheduled_plan_id = None
            subscription.scheduled_change_date = None
            subscription.pending_cancellation = False
            subscription.pending_cancellation_created_at = None

        # 7. Handle pending downgrade (merchant approved downgrade)
        # NOTE: The actual plan change and scheduled field handling is done in
        # SubscriptionManagementService.handle_plan_change() -> _apply_plan_change_core()
        # which detects timing (immediate vs next_cycle) and sets/clears fields appropriately.
        # We only need to clear the pending flags here if they weren't already cleared.
        elif subscription.pending_downgrade and status == "active":
            logger.info(f"[WEBHOOK] Pending downgrade already processed by handle_plan_change for subscription {subscription.id}")
            logger.debug(f"[WEBHOOK] Pending downgrade payload: {subscription_data}")
            # The core logic in _apply_plan_change_core() already:
            # - Detected timing (immediate vs next_cycle)
            # - Set/cleared scheduled_plan_id and scheduled_change_date appropriately
            # - Cleared pending_downgrade flags
            # No additional action needed here.

        # 8. Update store paused status based on subscription status
        if status == "active":
            if subscription.status == "active":
                store.paused = False
                logger.info(f"[WEBHOOK] Store {store.id} AI Agent resumed (subscription active)")
            else:
                logger.info(f"[WEBHOOK] Subscription active in Shopify but status={subscription.status} in DB for store {store.id}, keeping paused")
        elif status in ["frozen", "cancelled", "expired"]:
            # GAP-003: Only pause store if webhook is for current subscription
            current_shopify_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id or ""
            if current_shopify_id == shopify_subscription_id:
                store.paused = True
                logger.info(f"[WEBHOOK] Store {store.id} AI Agent paused (current subscription {status})")
                logger.debug(f"[WEBHOOK] Store pause payload: {subscription_data}")
            else:
                logger.info(f"[WEBHOOK] Ignoring {status} for old subscription {shopify_subscription_id} (current: {current_shopify_id})")

        subscription.updated_at = datetime.now(timezone.utc)

        # 9. Commit all changes
        try:
            session.commit()
            from app.services.billing_service import BillingService
            BillingService.invalidate_store_cache(store.id)
        except Exception as e:
            session.rollback()
            logger.error(f"[WEBHOOK] Failed to commit subscription update: {e}")
            raise

        return {
            "success": True,
            "subscription_id": str(subscription.id),
            "status": subscription.status,
            "action": "updated"
        }


async def handle_shop_update(payload: Dict[str, Any], shop_domain: str) -> Dict[str, Any]:
    """
    Handle SHOP_UPDATE webhook.

    This fires when shop details change, including plan changes.
    """
    shop_plan = payload.get("plan_name", "")

    logger.info(f"Shop update received for {shop_domain}, plan: {shop_plan}")

    with Session(engine) as session:
        store = session.query(Store).filter(Store.domain == shop_domain).first()
        if store:
            logger.info(f"Shop {shop_domain} is on {shop_plan} plan")
            return {"success": True, "action": "shop_updated"}

        return {"success": False, "error": "Store not found"}


async def _process_shopify_webhook_background(
    payload: Dict[str, Any],
    shop_domain: str,
    webhook_id: Optional[str],
    topic: str,
) -> None:
    """
    Background task to process Shopify webhook asynchronously.
    
    This allows the webhook endpoint to respond quickly to Shopify (< 5s timeout)
    while processing the webhook logic in the background.
    """
    handlers = {
        "app_subscriptions/update": handle_subscription_update,
        "app_purchases_one_time/update": lambda p, d: {"success": True, "action": "one_time_purchase"},
        "shops/update": handle_shop_update,
    }
    
    handler = handlers.get(topic)
    if not handler:
        logger.warning(f"No handler for topic in background task: {topic}")
        return
    
    try:
        result = await handler(payload, shop_domain)
        if webhook_id:
            _mark_webhook_processed(webhook_id)
        logger.info(f"Background webhook processing completed for {topic}: {result}")
    except Exception as e:
        logger.error(f"Error in background webhook processing: {e}", exc_info=True)


@router.post("/shopify")
async def shopify_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_shopify_topic: str = Header(None, alias="X-Shopify-Topic"),
    x_shopify_hmac_sha256: str = Header(None, alias="X-Shopify-Hmac-SHA256"),
    x_shopify_shop_domain: str = Header(None, alias="X-Shopify-Shop-Domain"),
    x_shopify_webhook_id: str = Header(None, alias="X-Shopify-Webhook-Id"),
):
    """
    Main Shopify webhook endpoint.

    Receives all Shopify webhooks and routes to appropriate handler.
    Uses background tasks to ensure quick response to Shopify (< 5s timeout).
    """
    try:
        body = await request.body()
    except ClientDisconnect:
        logger.warning(f"Shopify client disconnected before body was fully received: {x_shopify_topic}")
        return JSONResponse(status_code=204, content={"detail": "Client disconnected"})

    webhook_secret = getattr(settings, 'SHOPIFY_WEBHOOK_SECRET', None)
    if not webhook_secret:
        logger.error("SHOPIFY_WEBHOOK_SECRET not configured - webhook verification is required")
        raise HTTPException(status_code=500, detail="Webhook secret not configured")
    if not verify_shopify_webhook(body, x_shopify_hmac_sha256, webhook_secret):
        logger.error("Webhook HMAC verification failed")
        raise HTTPException(status_code=401, detail="Unauthorized")

    if x_shopify_webhook_id and _is_webhook_processed(x_shopify_webhook_id):
        logger.info(f"Webhook {x_shopify_webhook_id} already processed, skipping")
        return {"success": True, "message": "Webhook already processed"}

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        logger.error("Failed to parse webhook payload")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    logger.info(f"Received Shopify webhook: {x_shopify_topic} from {x_shopify_shop_domain}")
    logger.info(f"[WEBHOOK] Webhook ID: {x_shopify_webhook_id}, Topic: {x_shopify_topic}")
    logger.info(f"[WEBHOOK] Full payload for {x_shopify_topic}: {payload}")
    logger.info(f"[WEBHOOK] Payload type: {type(payload)}, Payload keys: {list(payload.keys()) if isinstance(payload, dict) else 'N/A'}")

    handlers = {
        "app_subscriptions/update": handle_subscription_update,
        "app_purchases_one_time/update": lambda p, d: {"success": True, "action": "one_time_purchase"},
        "shops/update": handle_shop_update,
    }

    handler = handlers.get(x_shopify_topic)
    if not handler:
        logger.warning(f"No handler for topic: {x_shopify_topic}")
        return {"success": True, "message": "Webhook received but not processed"}

    background_tasks.add_task(
        _process_shopify_webhook_background,
        payload,
        x_shopify_shop_domain,
        x_shopify_webhook_id,
        x_shopify_topic,
    )
    
    return {"success": True, "message": "Webhook received and queued for processing"}


@router.post("/shopify/register")
async def register_shopify_webhooks(store_id: str):
    """
    Register Shopify webhooks for a store.

    This should be called after app installation.
    Registers commerce webhooks, billing webhooks, and GDPR compliance webhooks.
    """
    from uuid import UUID

    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == UUID(store_id)).first()
        if not store:
            raise HTTPException(status_code=404, detail="Store not found")

        from app.services.shopify_billing_service import ShopifyBillingService

        commerce_callback_url = f"{settings.FRONTEND_URL}/api/webhooks"
        billing_callback_url = f"{settings.FRONTEND_URL}/api/webhooks/billing"

        graphql_mutation = """
        mutation webhookSubscriptionCreate($topic: WebhookSubscriptionTopic!, $webhookSubscription: WebhookSubscriptionInput!) {
            webhookSubscriptionCreate(topic: $topic, webhookSubscription: $webhookSubscription) {
                webhookSubscription {
                    id
                    topic
                    includeFields
                }
                userErrors {
                    field
                    message
                }
            }
        }
        """

        commerce_topics = [
            "CHECKOUTS_CREATE",
            "CHECKOUTS_UPDATE",
            "ORDERS_CREATE",
            "ORDERS_UPDATED",
            "ORDERS_PAID",
            "CUSTOMERS_CREATE",
            "CUSTOMERS_UPDATE",
            "CUSTOMERS_DELETE",
            "PRODUCTS_CREATE",
            "PRODUCTS_UPDATE",
            "APP_UNINSTALLED",
        ]

        billing_topics = [
            "SHOP_UPDATE",
            "APP_SUBSCRIPTIONS_UPDATE",
        ]

        registered = []
        errors = []

        valid_token = store.access_token
        if not valid_token:
            try:
                from app.services.shopify_token_service import ShopifyTokenService
                valid_token = await ShopifyTokenService.get_valid_access_token(store.id)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Cannot obtain valid access token: {str(e)}")

        async def _register_topic(topic: str, callback_url: str):
            variables = {
                "topic": topic,
                "webhookSubscription": {
                    "callbackUrl": callback_url,
                    "format": "JSON"
                }
            }
            try:
                response = await ShopifyBillingService._make_graphql_request(
                    shop_domain=store.domain,
                    access_token=valid_token,
                    query=graphql_mutation,
                    variables=variables
                )
                result = response.get("data", {}).get("webhookSubscriptionCreate", {})
                user_errors = result.get("userErrors", [])
                if user_errors:
                    already_exists = any("already" in str(e).lower() for e in user_errors)
                    if already_exists:
                        return (topic, True, None)
                    else:
                        return (topic, False, f"{topic}: {user_errors}")
                else:
                    return (topic, True, None)
            except Exception as exc:
                return (topic, False, f"{topic}: {str(exc)}")

        all_topics = [(t, commerce_callback_url) for t in commerce_topics] + [(t, billing_callback_url) for t in billing_topics]
        results = await asyncio.gather(*[_register_topic(t, cb) for t, cb in all_topics], return_exceptions=True)

        for r in results:
            if isinstance(r, Exception):
                errors.append(str(r))
            elif r[1]:
                registered.append(r[0])
            else:
                errors.append(r[2])

        return {
            "success": len(errors) == 0,
            "registered": registered,
            "errors": errors,
            "commerce_callback_url": commerce_callback_url,
            "billing_callback_url": billing_callback_url,
            "gdpr_note": "GDPR webhooks (CUSTOMERS_DATA_REQUEST, CUSTOMERS_REDACT, SHOP_REDACT) must be configured in Shopify Partner Dashboard or shopify.app.toml. They cannot be registered via webhookSubscriptionCreate mutation.",
        }


@router.get("/shopify/status")
async def get_webhook_status(store_id: str):
    """
    Check the current webhook registration status for a store.

    Lists all registered webhooks via Shopify API and compares against expected topics.
    """
    from uuid import UUID
    from app.services.shopify_token_service import ShopifyTokenService
    from app.services.shopify_billing_service import ShopifyBillingService

    try:
        store_uuid = UUID(store_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid store ID format")

    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_uuid).first()
        if not store:
            raise HTTPException(status_code=404, detail="Store not found")

    try:
        valid_token = await ShopifyTokenService.get_valid_access_token(store_uuid)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Cannot obtain valid access token: {str(e)}")

    shop_domain = store.myshopify_domain or store.domain

    try:
        query = """
        query {
            webhookSubscriptions(first: 50) {
                edges {
                    node {
                        id
                        topic
                        endpoint {
                            ... on WebhookHttpEndpoint {
                                callbackUrl
                            }
                        }
                    }
                }
            }
        }
        """
        response = await ShopifyBillingService._make_graphql_request(
            shop_domain=shop_domain,
            access_token=valid_token,
            query=query,
            variables={}
        )

        edges = response.get("data", {}).get("webhookSubscriptions", {}).get("edges", [])
        registered_webhooks = []
        for edge in edges:
            node = edge.get("node", {})
            endpoint = node.get("endpoint", {})
            registered_webhooks.append({
                "id": node.get("id"),
                "topic": node.get("topic"),
                "callbackUrl": endpoint.get("callbackUrl") if endpoint else None,
            })

        expected_topics = [
            "SHOP_UPDATE",
            "ORDERS_CREATE",
            "ORDERS_UPDATED",
            "CUSTOMERS_CREATE",
            "CUSTOMERS_UPDATE",
            "CUSTOMERS_DELETE",
            "PRODUCTS_CREATE",
            "PRODUCTS_UPDATE",
            "CHECKOUTS_CREATE",
            "CHECKOUTS_UPDATE",
            "APP_SUBSCRIPTIONS_UPDATE",
        ]

        registered_topics = {w["topic"] for w in registered_webhooks}
        missing_topics = [t for t in expected_topics if t not in registered_topics]
        extra_topics = [t for t in registered_topics if t not in expected_topics]

        return {
            "store_id": store_id,
            "shop_domain": shop_domain,
            "registered_webhooks": registered_webhooks,
            "registered_count": len(registered_webhooks),
            "expected_count": len(expected_topics),
            "missing_topics": missing_topics,
            "extra_topics": extra_topics,
            "is_healthy": len(missing_topics) == 0,
        }

    except Exception as e:
        logger.error(f"Failed to fetch webhook status for store {store_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch webhook status: {str(e)}")
