"""Cancellation Service for subscription management"""
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.db import engine
from app.models.billing import CancellationRequest, Subscription, Plan
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService
from app.core.billing_constants import get_plan_capped_amount
from app.core.exceptions import TokenExpiredError
import logging

logger = logging.getLogger(__name__)


class CancellationService:
    """Service for handling subscription cancellation with retention offers"""

    @staticmethod
    async def create_cancellation_request(
        store_id: UUID,
        subscription_id: UUID,
        reason_category: str,
        reason_details: str,
        experience_rating: int,
        nps_score: int
    ) -> CancellationRequest:
        """
        Create cancellation request with survey data.
        Returns retention offer options if eligible.
        """
        with Session(engine) as session:
            # Get subscription details
            subscription = session.query(Subscription).filter(
                Subscription.id == subscription_id,
                Subscription.store_id == store_id
            ).first()
            
            if not subscription:
                raise ValueError("Subscription not found")
            
            # Check if already cancelled
            if subscription.status == "cancelled":
                raise ValueError("Subscription is already cancelled")
            
            # Create cancellation request
            cancellation = CancellationRequest(
                store_id=store_id,
                subscription_id=subscription_id,
                reason_category=reason_category,
                reason_details=reason_details,
                experience_rating=experience_rating,
                nps_score=nps_score,
                status="pending"
            )
            
            session.add(cancellation)
            session.commit()
            session.refresh(cancellation)
            
            # Check for retention offers
            retention_offers = await CancellationService.get_retention_offers(store_id)
            cancellation.retention_offer_shown = len(retention_offers) > 0
            session.commit()
            
            session.expunge(cancellation)
            return cancellation

    @staticmethod
    async def get_retention_offers(store_id: UUID) -> List[Dict[str, Any]]:
        """
        Check and offer retention options before cancellation.
        Returns list of available retention offers.
        """
        with Session(engine) as session:
            store = session.query(Store).filter(Store.id == store_id).first()
            if not store:
                return []
            
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing"])
            ).first()
            
            if not subscription:
                return []
            
            plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
            if not plan:
                return []
            
            offers = []
            
            # Offer 1: Switch to Starter Plan (if on paid plan)
            if plan.slug != "starter":
                offers.append({
                    "type": "switch_to_starter",
                    "title": "Switch to Starter Plan",
                    "description": "Pay only when you make sales (revenue share)",
                    "benefits": [
                        "No monthly base fee",
                        "Keep your settings and data",
                        "Pay only when you generate revenue",
                        "Limited to 100 emails/month"
                    ]
                })
            
            # Offer 2: Pause Subscription
            offers.append({
                "type": "pause",
                "title": "Pause Subscription",
                "description": "Take a break for up to 90 days",
                "benefits": [
                    "No billing during pause",
                    "Keep all your settings",
                    "Automatic resume after 90 days"
                ]
            })
            
            return offers

    @staticmethod
    async def process_cancellation(cancellation_id: UUID) -> bool:
        """
        Process the cancellation with Shopify.

        Note: Cancellation takes effect immediately as Shopify's appSubscriptionCancel
        does not support period-end cancellation.

        Best Practice: Call external API first, then update database.
        """
        with Session(engine) as session:
            cancellation = session.query(CancellationRequest).filter(
                CancellationRequest.id == cancellation_id
            ).first()

            if not cancellation:
                logger.error(f"Cancellation request {cancellation_id} not found")
                return False

            if cancellation.status != "pending":
                logger.warning(f"Cancellation {cancellation_id} already processed: {cancellation.status}")
                return False

            try:
                # Get subscription and store
                subscription = session.query(Subscription).filter(
                    Subscription.id == cancellation.subscription_id
                ).first()

                if not subscription:
                    logger.error(f"Subscription {cancellation.subscription_id} not found")
                    return False

                store = session.query(Store).filter(Store.id == cancellation.store_id).first()

                # Step 1: Call Shopify API FIRST (before any database modifications)
                try:
                    shopify_result = await ShopifyBillingService.cancel_app_subscription(
                        store_id=cancellation.store_id,
                        prorate=False  # No prorated refund for cancellations
                    )

                    if not shopify_result.get("success"):
                        error_msg = shopify_result.get("error", "Unknown error")
                        logger.error(f"Shopify API cancellation failed: {error_msg}")
                        return False

                    logger.info(f"Shopify API cancellation succeeded for store {cancellation.store_id}")

                except Exception as e:
                    logger.error(f"Exception during Shopify API cancellation: {e}")
                    return False

                # Step 2: If Shopify API succeeds, update database (immediate effect)
                effective_date = datetime.now(timezone.utc)

                # Update cancellation request
                cancellation.status = "processed"
                cancellation.effective_date = effective_date
                cancellation.processed_at = effective_date

                # Update subscription status to cancelled (immediate effect)
                subscription.status = "cancelled"
                subscription.cancelled_at = effective_date
                subscription.shopify_status = "CANCELLED"
                subscription.pending_cancellation = False
                subscription.pending_cancellation_created_at = None

                # Pause the store (immediate effect)
                if store:
                    store.paused = True
                    logger.info(f"Store {cancellation.store_id} paused due to immediate cancellation")

                # Close any open billing summary
                from app.models.billing import StoreBillingSummary
                open_summary = session.query(StoreBillingSummary).filter(
                    StoreBillingSummary.store_id == cancellation.store_id,
                    StoreBillingSummary.status == "open"
                ).first()
                if open_summary:
                    open_summary.status = "closed"
                    open_summary.billing_period_end = effective_date
                    open_summary.updated_at = effective_date
                    logger.info(f"Closed billing summary {open_summary.id} for cancelled store {cancellation.store_id}")

                session.commit()

                # Invalidate billing cache so dashboard shows updated status
                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(cancellation.store_id)

                logger.info(f"Cancellation {cancellation_id} processed. Effective date: {effective_date}")

                session.expunge(cancellation)
                return True
            except Exception as e:
                logger.error(f"Failed to process cancellation {cancellation_id}: {e}")
                session.rollback()
                return False

    @staticmethod
    async def pause_subscription(store_id: UUID, days: int = 30) -> bool:
        """
        Pause subscription for specified days (max 90).
        Uses intermediate 'pausing' status to prevent race conditions with webhook.
        """
        if days > 90:
            raise ValueError("Pause period cannot exceed 90 days")

        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing"])  # Include pausing to handle retries
            ).first()

            if not subscription:
                raise ValueError("No active subscription found")
            
            # Prevent pausing if already pausing/paused
            if subscription.status in ["pausing", "paused"]:
                raise ValueError(f"Subscription is already {subscription.status}")

            try:
                # Calculate pause dates
                pause_end = datetime.now(timezone.utc) + timedelta(days=days)
                pause_start = datetime.now(timezone.utc)

                # Step 1: Set intermediate "pausing" status FIRST (before Shopify call)
                # This prevents race condition if webhook arrives early
                subscription.status = "pausing"
                subscription.pause_start = pause_start
                subscription.pause_end = pause_end
                session.commit()
                logger.info(f"Set status to 'pausing' for subscription {subscription.id}")

                # Step 2: Cancel Shopify AppSubscription
                # Note: Shopify AppSubscription API doesn't support native pause
                # We cancel the current subscription with prorated refund and will create a new one on resume
                shopify_cancelled = False
                logger.info(f"Calling Shopify to cancel AppSubscription for store {store_id}")
                try:
                    shopify_result = await ShopifyBillingService.cancel_app_subscription(
                        store_id=store_id,
                        prorate=True  # Immediate cancellation with prorated refund for pause
                    )
                    if shopify_result.get("success"):
                        logger.info(f"Shopify AppSubscription cancelled successfully for pause: {store_id}")
                        shopify_cancelled = True
                    else:
                        logger.error(f"Failed to cancel Shopify AppSubscription for pause: {shopify_result.get('error')}")
                except Exception as e:
                    logger.error(f"Error pausing Shopify AppSubscription: {e}")
                    # Continue with local pause even if Shopify fails

                # Step 3: Set final "paused" status
                subscription.status = "paused"
                session.commit()
                logger.info(f"Set status to 'paused' for subscription {subscription.id}")

                # Also pause the store's AI Agent
                store = session.query(Store).filter(Store.id == store_id).first()
                if store:
                    store.paused = True
                    session.commit()
                    logger.info(f"Store {store_id} AI Agent paused due to subscription pause")

                # Invalidate billing cache so dashboard shows updated status
                from app.services.billing_service import BillingService
                BillingService.invalidate_store_cache(store_id)

                logger.info(f"Subscription for store {store_id} paused until {pause_end}")

                return True
            except Exception as e:
                logger.error(f"Failed to pause subscription for store {store_id}: {e}")
                # Rollback to previous status on error
                subscription.status = "active"
                session.commit()
                raise

    @staticmethod
    async def resume_subscription(store_id: UUID) -> Dict[str, Any]:
        """
        Resume a paused subscription.
        
        This creates a new Shopify AppSubscription and returns a confirmation_url
        for merchant approval. The database is NOT updated here - it will be updated
        in the Shopify callback after merchant approval.
        
        Returns:
            Dict with success status and confirmation_url if merchant approval is needed
        """
        with Session(engine) as session:
            # Include both "paused" and "pausing" in query
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["paused", "pausing"])
            ).first()
            
            if not subscription:
                raise ValueError("No paused or pausing subscription found")
            
            # If currently pausing, convert to paused first
            if subscription.status == "pausing":
                logger.info(f"Subscription {subscription.id} is in 'pausing' state, converting to 'paused'")
                subscription.status = "paused"
                session.commit()
            
            # Clear cancelled_at for fresh resume (resubscribe case)
            # This handles the case where a subscription was previously cancelled then paused
            if subscription.cancelled_at:
                logger.info(f"Subscription {subscription.id} has cancelled_at set, clearing for resume")
                subscription.cancelled_at = None
                session.commit()
            
            try:
                # Create Shopify AppSubscription FIRST (before updating database)
                # Database will be updated in the callback after merchant approval
                confirmation_url = None
                store = session.query(Store).filter(Store.id == store_id).first()
                plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()

                if not store or not plan:
                    logger.error(f"Cannot resume - store or plan not found for {store_id}")
                    return {
                        "success": False,
                        "message": "Store or plan not found",
                        "confirmation_url": None
                    }

                if not store.onboarding_complete:
                    return {
                        "success": False,
                        "message": "Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.",
                        "confirmation_url": None
                    }

                # Use myshopify_domain if available, otherwise fall back to domain
                shop_domain = store.myshopify_domain or store.domain
                
                # Create new AppSubscription in Shopify with proper return URL
                from app.services.shopify_billing_service import get_billing_callback_url
                callback_url = get_billing_callback_url()
                return_url = f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=resume&store_id={store_id}"
                
                result = await ShopifyBillingService.create_app_subscription(
                    store_id=store_id,
                    plan_name=plan.name,
                    plan_slug=plan.slug,
                    base_price=float(plan.price_monthly),
                    capped_amount=get_plan_capped_amount(plan.slug),
                    trial_days=0,
                    return_url=return_url
                )

                if result.get("success"):
                    logger.info(f"Shopify AppSubscription created for resume, store {store_id}")
                    confirmation_url = result.get("confirmation_url")
                    return {
                        "success": True,
                        "confirmation_url": confirmation_url,
                        "message": "Please approve the subscription in Shopify"
                    }
                else:
                    error_msg = result.get('error', 'Unknown error')
                    logger.error(f"Failed to create Shopify AppSubscription for resume: {error_msg}")
                    return {
                        "success": False,
                        "message": f"Failed to create Shopify billing: {error_msg}",
                        "confirmation_url": None
                    }
                    
            except Exception as e:
                logger.error(f"Failed to resume subscription for store {store_id}: {e}")
                return {"success": False, "message": str(e), "confirmation_url": None}

    @staticmethod
    async def switch_to_starter_plan(store_id: UUID) -> Dict[str, Any]:
        """
        Switch store to Starter plan ($0 base + revenue share).
        
        Returns:
            Dict with success status and confirmation_url if merchant approval is needed
        """
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pausing"])
            ).first()

            if not subscription:
                raise ValueError("No active subscription found")

            # Get Starter plan
            starter_plan = session.query(Plan).filter(Plan.slug == "starter").first()
            if not starter_plan:
                raise ValueError("Starter plan not found")

            try:
                # Create Shopify AppSubscription FIRST (before updating database)
                # Database will be updated in the callback after merchant approval
                confirmation_url = None
                store = session.query(Store).filter(Store.id == store_id).first()
                
                if not store:
                    logger.error(f"Cannot switch to Starter - store not found for {store_id}")
                    return {
                        "success": False,
                        "message": "Store not found",
                        "confirmation_url": None
                    }
                
                if not store.onboarding_complete:
                    return {
                        "success": False,
                        "message": "Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.",
                        "confirmation_url": None
                    }
                
                if not subscription.shopify_subscription_id:
                    logger.info(f"No Shopify subscription to update for store {store_id}")
                    subscription.plan_id = starter_plan.id
                    from app.services.billing_service import BillingService
                    BillingService.sync_tenant_plan(store_id, starter_plan.slug, session)
                    session.commit()
                    return {
                        "success": True,
                        "confirmation_url": None,
                        "message": "Switched to Starter plan"
                    }

                # Use myshopify_domain if available, otherwise fall back to domain
                shop_domain = store.myshopify_domain or store.domain
                
                from app.services.shopify_billing_service import get_billing_callback_url
                callback_url = get_billing_callback_url()
                return_url = f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=switch_to_starter&store_id={store_id}"

                subscription.pending_downgrade = True
                subscription.pending_downgrade_plan_id = starter_plan.id
                subscription.pending_downgrade_created_at = datetime.now(timezone.utc)
                session.commit()
                logger.info(f"Set pending_downgrade=True for store {store_id}, target plan={starter_plan.slug}")

                from app.services.shopify_token_service import ShopifyTokenService
                valid_token = await ShopifyTokenService.get_valid_access_token(store_id)

                result = await ShopifyBillingService.update_app_subscription_plan(
                    store_id=store_id,
                    store_domain=shop_domain,
                    access_token=valid_token,
                    current_subscription_id=subscription.shopify_subscription_id,
                    new_plan_name=starter_plan.name,
                    new_plan_slug=starter_plan.slug,
                    new_base_price=float(starter_plan.price_monthly),
                    revenue_share_percentage=float(starter_plan.revenue_share_percentage),
                    return_url=return_url,
                    replacement_behavior="STANDARD",
                    capped_amount=get_plan_capped_amount(starter_plan.slug)
                )
                
                if result.get("success"):
                    logger.info(f"Shopify AppSubscription update initiated for Starter plan, store {store_id}")
                    confirmation_url = result.get("confirmation_url")
                    # Store the pending plan change (plan_id will be updated in callback)
                    return {
                        "success": True,
                        "confirmation_url": confirmation_url,
                        "message": "Please approve the plan change in Shopify"
                    }
                else:
                    error_msg = result.get('error', 'Unknown error')
                    logger.error(f"Failed to update Shopify AppSubscription for Starter plan: {error_msg}")
                    return {
                        "success": False,
                        "message": f"Failed to update Shopify billing: {error_msg}",
                        "confirmation_url": None
                    }
                    
            except Exception as e:
                logger.error(f"Failed to switch store {store_id} to Starter plan: {e}")
                return {"success": False, "message": str(e), "confirmation_url": None}

    @staticmethod
    async def get_cancellation_status(store_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Get cancellation status for a store.
        """
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id
            ).first()
            
            if not subscription:
                return None
            
            cancellation = session.query(CancellationRequest).filter(
                CancellationRequest.subscription_id == subscription.id,
                CancellationRequest.status.in_(["pending", "processed"])
            ).order_by(CancellationRequest.created_at.desc()).first()
            
            if not cancellation:
                return None
            
            return {
                "status": cancellation.status,
                "effective_date": cancellation.effective_date.isoformat() if cancellation.effective_date else None,
                "reason_category": cancellation.reason_category,
            }

    @staticmethod
    async def cancel_subscription_with_survey(
        store_id: UUID,
        primary_reason: str,
        specific_reasons: List[str],
        satisfaction_rating: int,
        feedback: str,
        would_recommend: bool,
        alternative_solution: Optional[str] = None,
        retention_offer_shown: bool = True,
        nps_score: Optional[int] = None,
        survey_skipped: bool = False
    ) -> Dict[str, Any]:
        """
        Cancel subscription with survey data.
        Creates a cancellation request and processes it immediately.

        Best Practice: Call external API first, then update database.
        This ensures data consistency - if Shopify API fails, we don't modify database.
        """
        # Step 1: Call Shopify API FIRST (before any database modifications)
        # This follows the best practice: external API first, then database
        try:
            shopify_result = await ShopifyBillingService.cancel_app_subscription(
                store_id=store_id,
                prorate=False  # No prorated refund for cancellations
            )

            if not shopify_result.get("success"):
                error_msg = shopify_result.get("error", "Unknown error")
                logger.error(f"Shopify API cancellation failed for store {store_id}: {error_msg}")
                raise ValueError(f"Failed to cancel subscription: {error_msg}")

            logger.info(f"Shopify API cancellation succeeded for store {store_id}")

        except TokenExpiredError:
            raise
        except Exception as e:
            logger.error(f"Exception during Shopify API cancellation for store {store_id}: {e}")
            raise ValueError(f"Failed to cancel subscription: {str(e)}")

        # Step 2: If Shopify API succeeds, update database
        with Session(engine) as session:
            # Get subscription
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pending"])
            ).first()

            if not subscription:
                logger.warning(f"No active subscription found in database for store {store_id} after Shopify cancellation")
                # Still return success since Shopify was cancelled
                return {
                    "status": "success",
                    "message": "Subscription cancelled in Shopify (database already updated or not found)",
                    "effective_date": datetime.now(timezone.utc).isoformat()
                }

            # Get store for pausing
            store = session.query(Store).filter(Store.id == store_id).first()

            # Create cancellation request (always created for survey data)
            cancellation = CancellationRequest(
                store_id=store_id,
                subscription_id=subscription.id,
                reason_category=primary_reason,
                reason_details=feedback,
                experience_rating=satisfaction_rating,
                nps_score=nps_score if nps_score is not None else (8 if would_recommend else 5),
                status="processed",
                processed_at=datetime.now(timezone.utc),
                effective_date=datetime.now(timezone.utc),
                retention_offer_shown=retention_offer_shown,
                survey_skipped=survey_skipped
            )

            session.add(cancellation)

            # Update subscription status to cancelled (immediate effect)
            effective_date = datetime.now(timezone.utc)
            subscription.status = "cancelled"
            subscription.cancelled_at = effective_date
            subscription.shopify_status = "CANCELLED"

            # Clear any pending cancellation flags if they exist
            if hasattr(subscription, 'pending_cancellation'):
                subscription.pending_cancellation = False
            if hasattr(subscription, 'pending_cancellation_created_at'):
                subscription.pending_cancellation_created_at = None

            # Pause the store (immediate effect)
            if store:
                store.paused = True
                logger.info(f"Store {store_id} paused due to immediate cancellation")

            # Close any open billing summary
            from app.models.billing import StoreBillingSummary
            open_summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == store_id,
                StoreBillingSummary.status == "open"
            ).first()
            if open_summary:
                open_summary.status = "closed"
                open_summary.billing_period_end = effective_date
                open_summary.updated_at = effective_date
                logger.info(f"Closed billing summary {open_summary.id} for cancelled store {store_id}")

            session.commit()
            session.refresh(cancellation)

            # Invalidate billing cache so dashboard shows updated status
            from app.services.billing_service import BillingService
            BillingService.invalidate_store_cache(store_id)

            logger.info(f"Cancellation completed for store {store_id}. Effective date: {effective_date}")

            return {
                "status": "success",
                "message": "Subscription cancelled successfully",
                "cancellation_id": str(cancellation.id),
                "effective_date": effective_date.isoformat()
            }

    @staticmethod
    async def resubscribe_subscription(store_id: UUID) -> Dict[str, Any]:
        """
        Create a new subscription for a previously cancelled store.
        This is essentially a fresh subscription creation.
        """
        with Session(engine) as session:
            # Find the cancelled subscription
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status == "cancelled"
            ).order_by(Subscription.cancelled_at.desc()).first()

            if not subscription:
                raise ValueError("No cancelled subscription found")

            store = session.query(Store).filter(Store.id == store_id).first()
            plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()

            if not store or not plan:
                logger.error(f"Cannot resubscribe - store or plan not found for {store_id}")
                return {
                    "success": False,
                    "message": "Store or plan not found",
                    "confirmation_url": None
                }

            if not store.onboarding_complete:
                return {
                    "success": False,
                    "message": "Cannot perform billing changes while onboarding is incomplete. Please complete onboarding first.",
                    "confirmation_url": None
                }

            try:
                # Create new Shopify AppSubscription
                shop_domain = store.myshopify_domain or store.domain

                from app.services.shopify_billing_service import get_billing_callback_url
                callback_url = get_billing_callback_url()
                return_url = f"{callback_url}/api/v1/billing/shopify-callback?shop={shop_domain}&action=resubscribe&store_id={store_id}"

                result = await ShopifyBillingService.create_app_subscription(
                    store_id=store_id,
                    plan_name=plan.name,
                    plan_slug=plan.slug,
                    base_price=float(plan.price_monthly),
                    capped_amount=get_plan_capped_amount(plan.slug),
                    trial_days=0,
                    return_url=return_url
                )

                if result.get("success"):
                    logger.info(f"Shopify AppSubscription created for resubscribe, store {store_id}")
                    confirmation_url = result.get("confirmation_url")
                    return {
                        "success": True,
                        "confirmation_url": confirmation_url,
                        "message": "Please approve the subscription in Shopify"
                    }
                else:
                    error_msg = result.get('error', 'Unknown error')
                    logger.error(f"Failed to create Shopify AppSubscription for resubscribe: {error_msg}")
                    return {
                        "success": False,
                        "message": f"Failed to create Shopify billing: {error_msg}",
                        "confirmation_url": None
                    }

            except Exception as e:
                logger.error(f"Failed to resubscribe subscription for store {store_id}: {e}")
                return {"success": False, "message": str(e), "confirmation_url": None}

    @staticmethod
    async def mark_subscription_cancelled_on_uninstall(store_id: UUID) -> bool:
        """
        Mark subscription as cancelled when app is uninstalled.
        Shopify automatically cancels AppSubscriptions on uninstall,
        so we only need to update our local database record.
        """
        with Session(engine) as session:
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id,
                Subscription.status.in_(["active", "pending", "trialing", "paused", "pending_cancellation", "pausing"])
            ).order_by(Subscription.created_at.desc()).first()

            if not subscription:
                logger.info(f"No active subscription found to cancel on uninstall for store {store_id}")
                return True

            try:
                subscription.status = "cancelled"
                subscription.cancelled_at = datetime.now(timezone.utc)
                subscription.shopify_status = "CANCELLED"
                subscription.pending_cancellation = False
                if hasattr(subscription, 'pending_cancellation_created_at'):
                    subscription.pending_cancellation_created_at = None
                session.commit()
                logger.info(f"Subscription {subscription.id} marked as cancelled on uninstall for store {store_id}")
                try:
                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(store_id)
                except Exception as cache_err:
                    logger.warning(f"Failed to invalidate billing cache for store {store_id}: {cache_err}")
                return True
            except Exception as e:
                session.rollback()
                logger.error(f"Failed to mark subscription cancelled on uninstall for store {store_id}: {e}")
                return False
