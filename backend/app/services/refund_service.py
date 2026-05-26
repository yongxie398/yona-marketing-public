"""Refund Service for processing refund requests

Shopify App Store Requirement 1.1.15 — Refund Processing:
Refunds for app charges MUST be processed through the original payment processor.
For Shopify app billing, the correct approach is:

1. appCreditCreate (Partner API) — Issues an App Credit that discounts the merchant's
   next Shopify bill. This is the ONLY programmatic refund method for app charges.
   Used by this service via ShopifyBillingService.create_app_credit().

2. refundCreate / returnProcess (Admin API) — These mutations are for refunding
   STORE ORDERS to customers, NOT for app billing refunds. They are not applicable here.

3. Cash refunds to the merchant's original payment method require manual action via
   the Shopify Partner Dashboard (no API available for this).

This service does NOT refund to gift cards, cashback wallets, or any method other
than the original payment method via Shopify's billing system (appCreditCreate).
"""
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.db import engine
from app.models.billing import RefundRequest, RefundPolicy, Invoice, Subscription, BillingEvent, StoreBillingSummary
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService
from app.services.email_service import EmailService
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class RefundService:
    """Service for handling refund requests and processing"""

    @staticmethod
    async def check_eligibility(store_id: UUID, invoice_id: UUID) -> Dict[str, Any]:
        """
        Check if an invoice is eligible for refund based on policy rules.
        
        Returns:
            Dict with eligibility status, reason, and auto_eligible flag
        """
        with Session(engine) as session:
            # Get invoice details
            invoice = session.query(Invoice).filter(
                Invoice.id == invoice_id,
                Invoice.store_id == store_id
            ).first()
            
            if not invoice:
                return {
                    "eligible": False,
                    "eligibility_status": "ineligible",
                    "reason": "Invoice not found",
                    "auto_eligible": False
                }
            
            # Check if invoice is paid
            if invoice.status != "paid":
                return {
                    "eligible": False,
                    "eligibility_status": "ineligible",
                    "reason": "Invoice must be paid to request refund",
                    "auto_eligible": False
                }
            
            # Summary invoices cannot be refunded directly
            if invoice.invoice_type == "summary":
                return {
                    "eligible": False,
                    "eligibility_status": "ineligible",
                    "reason": "Summary invoices cannot be refunded directly. Please refund individual event invoices.",
                    "auto_eligible": False
                }
            
            # Check if already refunded
            existing_refund = session.query(RefundRequest).filter(
                RefundRequest.invoice_id == invoice_id,
                RefundRequest.status.in_(["pending", "approved", "processing", "completed"])
            ).first()
            
            if existing_refund:
                return {
                    "eligible": False,
                    "eligibility_status": "ineligible",
                    "reason": "Refund already requested for this invoice",
                    "auto_eligible": False
                }
            
            # Get store's subscription to determine plan
            subscription = session.query(Subscription).filter(
                Subscription.store_id == store_id
            ).first()
            
            plan_slug = "starter"
            if subscription:
                # Get plan details
                from app.models.billing import Plan
                plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
                if plan:
                    plan_slug = plan.slug
            
            # Get refund policy for plan
            policy = session.query(RefundPolicy).filter(
                RefundPolicy.plan_slug == plan_slug,
                RefundPolicy.is_active == True
            ).first()
            
            if not policy:
                # Use default policy
                policy = RefundPolicy(
                    plan_slug=plan_slug,
                    auto_refund_days=14,
                    auto_refund_max_amount=Decimal("100.00"),
                    prorated_refund_enabled=True
                )
            
            # Check time window
            invoice_age_days = (datetime.now(timezone.utc) - invoice.created_at).days
            if invoice_age_days > policy.auto_refund_days:
                return {
                    "eligible": True,
                    "eligibility_status": "manual_review",
                    "reason": f"Invoice is {invoice_age_days} days old. Outside {policy.auto_refund_days}-day automatic refund window. Requires admin review.",
                    "auto_eligible": False,
                    "invoice_amount": float(invoice.amount),
                    "invoice_age_days": invoice_age_days
                }
            
            # Check amount limit for auto-refund
            if invoice.amount > policy.auto_refund_max_amount:
                return {
                    "eligible": True,
                    "eligibility_status": "manual_review",
                    "reason": f"Invoice amount (${invoice.amount}) exceeds automatic refund limit (${policy.auto_refund_max_amount}). Requires admin review.",
                    "auto_eligible": False,
                    "invoice_amount": float(invoice.amount),
                    "invoice_age_days": invoice_age_days
                }
            
            # Check for previous refunds (first refund only for auto)
            previous_refunds = session.query(RefundRequest).filter(
                RefundRequest.store_id == store_id,
                RefundRequest.status == "completed"
            ).count()
            
            if previous_refunds > 0:
                return {
                    "eligible": True,
                    "eligibility_status": "manual_review",
                    "reason": "Store has previous refunds. Requires admin review.",
                    "auto_eligible": False,
                    "invoice_amount": float(invoice.amount),
                    "invoice_age_days": invoice_age_days
                }
            
            # Note: Shopify does not expose dispute information for app charges via API.
            # The ShopifyPaymentsDispute object is only for customer-to-merchant disputes.
            # For app billing issues, merchants request refunds directly.
            # We monitor subscription status via webhooks (app_subscriptions/update)
            # to detect payment failures or frozen stores.
            
            # All checks passed - auto eligible
            return {
                "eligible": True,
                "eligibility_status": "auto_eligible",
                "reason": "Invoice qualifies for automatic refund",
                "auto_eligible": True,
                "invoice_amount": float(invoice.amount),
                "invoice_age_days": invoice_age_days,
                "max_refund_amount": float(policy.auto_refund_max_amount)
            }

    @staticmethod
    async def restore_free_tier_for_refund(
        store_id: UUID,
        free_tier_used: float,
        session: Session
    ) -> Dict[str, Any]:
        """Restore free tier when an order is refunded.
        
        Args:
            store_id: The store UUID
            free_tier_used: Amount of free tier to restore
            session: Database session
            
        Returns:
            Dict with success status and restored amount
        """
        try:
            from app.core.billing_constants import FREE_TIER_AMOUNT
            from app.services.billing_cycle_manager import BillingCycleManager
            
            # Ensure fresh billing period before adjusting (GAP-005)
            period = BillingCycleManager.ensure_fresh_billing_period(session, store_id)

            if period is None:
                return {
                    "success": True,
                    "restored_amount": 0,
                    "old_remaining": 0,
                    "new_remaining": 0
                }

            summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == store_id,
                StoreBillingSummary.status == "open"
            ).first()

            if summary:
                old_remaining = float(summary.free_tier_remaining or 0)
                summary.free_tier_remaining = min(FREE_TIER_AMOUNT, old_remaining + free_tier_used)
                restored_amount = summary.free_tier_remaining - old_remaining
                
                return {
                    "success": True,
                    "restored_amount": restored_amount,
                    "old_remaining": old_remaining,
                    "new_remaining": summary.free_tier_remaining
                }
            
            return {
                "success": False,
                "error": "No open billing summary found"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    @staticmethod
    async def adjust_billing_summary_for_refund(
        store_id: UUID,
        billing_event: BillingEvent,
        session: Session
    ) -> Dict[str, Any]:
        """Adjust billing summary when an order is refunded.
        
        Args:
            store_id: The store UUID
            billing_event: The billing event for the refunded order
            session: Database session
            
        Returns:
            Dict with success status and adjustment details
        """
        try:
            from app.services.billing_cycle_manager import BillingCycleManager
            
            # Ensure fresh billing period before adjusting (GAP-005)
            period = BillingCycleManager.ensure_fresh_billing_period(session, store_id)

            if period is None:
                return {
                    "success": True,
                    "message": "Billing summary update skipped"
                }

            summary = session.query(StoreBillingSummary).filter(
                StoreBillingSummary.store_id == store_id,
                StoreBillingSummary.status == "open"
            ).first()

            if summary:
                summary.total_recovered_revenue = max(0, float(summary.total_recovered_revenue or 0) - float(billing_event.revenue_amount or 0))
                summary.billable_revenue = max(0, float(summary.billable_revenue or 0) - float(billing_event.billable_revenue or 0))
                summary.calculated_fee = max(0, float(summary.calculated_fee or 0) - float(billing_event.calculated_fee or 0))
                
                return {
                    "success": True,
                    "message": "Billing summary adjusted for refund"
                }
            
            return {
                "success": False,
                "error": "No open billing summary found"
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    @staticmethod
    async def create_refund_request(
        store_id: UUID,
        invoice_id: UUID,
        reason_category: str,
        reason_details: str,
        requested_by: UUID
    ) -> RefundRequest:
        """
        Create a new refund request.
        
        Returns:
            RefundRequest object
        """
        with Session(engine) as session:
            # Get invoice
            invoice = session.query(Invoice).filter(
                Invoice.id == invoice_id,
                Invoice.store_id == store_id
            ).first()
            
            if not invoice:
                raise ValueError("Invoice not found")
            
            # Check eligibility
            eligibility = await RefundService.check_eligibility(store_id, invoice_id)
            
            if not eligibility["eligible"]:
                raise ValueError(f"Invoice not eligible for refund: {eligibility['reason']}")
            
            # Create refund request
            refund = RefundRequest(
                store_id=store_id,
                invoice_id=invoice_id,
                amount_requested=invoice.amount,
                currency=invoice.currency or "USD",
                reason_category=reason_category,
                reason_details=reason_details,
                requested_by=requested_by,
                eligibility_status=eligibility["eligibility_status"],
                status="pending"
            )
            
            session.add(refund)
            session.commit()
            session.refresh(refund)
            
            # If auto-eligible, process immediately
            if eligibility["auto_eligible"]:
                await RefundService.process_auto_refund(refund.id)
            
            return refund

    @staticmethod
    async def process_auto_refund(refund_request_id: UUID) -> bool:
        """
        Automatically process eligible refunds via Shopify API.
        
        Returns:
            True if successful, False otherwise
        """
        with Session(engine) as session:
            refund = session.query(RefundRequest).filter(
                RefundRequest.id == refund_request_id
            ).first()
            
            if not refund:
                logger.error(f"Refund request {refund_request_id} not found")
                return False
            
            # Verify auto-eligibility
            if refund.eligibility_status != "auto_eligible":
                logger.warning(f"Refund {refund_request_id} is not auto-eligible")
                refund.status = "pending_review"
                session.commit()
                return False
            
            try:
                # Get store
                store = session.query(Store).filter(Store.id == refund.store_id).first()
                if not store:
                    logger.error(f"Store {refund.store_id} not found")
                    return False
                
                # Get invoice
                invoice = session.query(Invoice).filter(Invoice.id == refund.invoice_id).first()
                if not invoice:
                    logger.error(f"Invoice {refund.invoice_id} not found")
                    return False
                
                # Process refund via Shopify App Credit
                # Note: Shopify doesn't have a direct "refund" API for app charges.
                # We use appCreditCreate to issue a credit that discounts their next Shopify bill.
                # For actual cash refunds, admin must use Partner Dashboard manually.
                
                try:
                    credit_result = await ShopifyBillingService.create_app_credit(
                        store_id=refund.store_id,
                        amount=float(refund.amount_requested),
                        description=f"Refund for invoice {invoice.id} - {refund.reason_category or 'Refund request'}",
                        test=getattr(invoice, 'is_test', False)
                    )
                    
                    if credit_result.get("success"):
                        # Get the billing event for this invoice to restore free tier
                        billing_event = session.query(BillingEvent).filter(
                            BillingEvent.invoice_id == refund.invoice_id
                        ).first()
                        
                        if billing_event:
                            # Restore free tier
                            if billing_event.free_tier_used and billing_event.free_tier_used > 0:
                                restore_result = await RefundService.restore_free_tier_for_refund(
                                    store_id=refund.store_id,
                                    free_tier_used=billing_event.free_tier_used,
                                    session=session
                                )
                                if restore_result["success"]:
                                    logger.info(f"Restored {restore_result['restored_amount']} free tier for refund {refund.id}")
                            
                            # Adjust billing summary
                            adjust_result = await RefundService.adjust_billing_summary_for_refund(
                                store_id=refund.store_id,
                                billing_event=billing_event,
                                session=session
                            )
                            if adjust_result["success"]:
                                logger.info(f"Billing summary adjusted for refund {refund.id}")
                        
                        refund.shopify_credit_id = credit_result.get("credit_id")
                        refund.status = "completed"
                        refund.amount_approved = refund.amount_requested
                        refund.reviewed_at = datetime.now(timezone.utc)
                        refund.processed_at = datetime.now(timezone.utc)
                        refund.admin_notes = f"App credit created: {credit_result.get('credit_id')}. Credit will be applied to merchant's next Shopify bill under 'Apps' section."
                        session.commit()
                        
                        from app.services.billing_service import BillingService
                        BillingService.invalidate_store_cache(refund.store_id)
                        
                        # Send confirmation email to merchant
                        await RefundService._send_refund_confirmation_email(refund, store)
                        
                        logger.info(f"Auto-refund {refund.id} processed via app credit: {credit_result.get('credit_id')}")
                    else:
                        # Credit creation failed - mark for manual review
                        refund.status = "pending_review"
                        refund.admin_notes = f"Auto credit creation failed: {credit_result.get('error')}"
                        session.commit()
                        logger.error(f"Failed to create app credit for refund {refund.id}: {credit_result.get('error')}")
                        return False
                        
                except Exception as credit_error:
                    logger.error(f"Exception during app credit creation: {credit_error}")
                    refund.status = "pending_review"
                    refund.admin_notes = f"Auto processing error: {str(credit_error)}"
                    session.commit()
                    return False
                
                session.expunge(refund)
                return True
            except Exception as e:
                logger.error(f"Failed to process auto-refund {refund_request_id}: {e}")
                return False

    @staticmethod
    async def approve_refund(
        refund_request_id: UUID,
        approved_amount: Decimal,
        reviewed_by: UUID
    ) -> bool:
        """
        Admin approval for manual review refunds.
        """
        with Session(engine) as session:
            refund = session.query(RefundRequest).filter(
                RefundRequest.id == refund_request_id
            ).first()
            
            if not refund:
                logger.error(f"Refund request {refund_request_id} not found")
                return False
            
            if refund.status not in ["pending", "pending_review"]:
                logger.warning(f"Refund {refund_request_id} already processed: {refund.status}")
                return False
            
            # Get store
            store = session.query(Store).filter(Store.id == refund.store_id).first()
            if not store:
                logger.error(f"Store {refund.store_id} not found")
                return False
            
            refund.status = "approved"
            refund.amount_approved = approved_amount
            refund.reviewed_by = reviewed_by
            refund.reviewed_at = datetime.now(timezone.utc)
            session.commit()
            
            logger.info(f"Refund {refund_request_id} approved by admin {reviewed_by}, amount: {approved_amount}")
            
            # Process refund via Shopify App Credit
            try:
                credit_result = await ShopifyBillingService.create_app_credit(
                    store_id=refund.store_id,
                    amount=float(approved_amount),
                    description=f"Refund for invoice {refund.invoice_id} - Admin approved",
                    test=False
                )
                
                if credit_result.get("success"):
                    refund.shopify_credit_id = credit_result.get("credit_id")
                    refund.status = "completed"
                    refund.processed_at = datetime.now(timezone.utc)
                    session.commit()
                    
                    from app.services.billing_service import BillingService
                    BillingService.invalidate_store_cache(refund.store_id)
                    
                    # Send confirmation email
                    await RefundService._send_refund_confirmation_email(refund, store)
                    
                    logger.info(f"Admin-approved refund {refund_request_id} processed via app credit: {credit_result.get('credit_id')}")
                else:
                    # Credit creation failed
                    refund.status = "approved"  # Keep as approved, but not completed
                    refund.admin_notes = f"Credit creation failed: {credit_result.get('error')}. Manual Partner Dashboard refund required."
                    session.commit()
                    logger.error(f"Failed to create app credit for admin-approved refund {refund_request_id}: {credit_result.get('error')}")
                    
                    # Notify admin that manual action is needed
                    await RefundService._notify_admin_credit_failure(refund, credit_result.get('error'))
                    
            except Exception as e:
                logger.error(f"Exception during admin refund processing: {e}")
                refund.admin_notes = f"Processing error: {str(e)}. Manual Partner Dashboard refund required."
                session.commit()
            
            session.expunge(refund)
            return True

    @staticmethod
    async def reject_refund(
        refund_request_id: UUID,
        rejection_reason: str,
        reviewed_by: UUID
    ) -> bool:
        """
        Admin rejection for manual review refunds.
        """
        with Session(engine) as session:
            refund = session.query(RefundRequest).filter(
                RefundRequest.id == refund_request_id
            ).first()
            
            if not refund:
                logger.error(f"Refund request {refund_request_id} not found")
                return False
            
            if refund.status not in ["pending", "pending_review"]:
                logger.warning(f"Refund {refund_request_id} already processed: {refund.status}")
                return False
            
            refund.status = "rejected"
            refund.admin_notes = rejection_reason
            refund.reviewed_by = reviewed_by
            refund.reviewed_at = datetime.now(timezone.utc)
            session.commit()
            
            from app.services.billing_service import BillingService
            BillingService.invalidate_store_cache(refund.store_id)
            
            logger.info(f"Refund {refund_request_id} rejected by admin {reviewed_by}, reason: {rejection_reason}")
            
            # Send rejection email to merchant using existing campaign email infrastructure
            try:
                # Get store
                store = session.query(Store).filter(Store.id == refund.store_id).first()
                if store:
                    await RefundService._send_refund_rejection_email(refund, store, rejection_reason)
                else:
                    logger.warning(f"Store {refund.store_id} not found, cannot send rejection email")
                    
            except Exception as e:
                logger.error(f"Error sending rejection email: {e}")
            
            session.expunge(refund)
            return True

    @staticmethod
    async def get_refund_request(refund_id: UUID, store_id: UUID) -> Optional[RefundRequest]:
        """
        Get a specific refund request.
        """
        with Session(engine) as session:
            return session.query(RefundRequest).filter(
                RefundRequest.id == refund_id,
                RefundRequest.store_id == store_id
            ).first()

    @staticmethod
    async def list_refund_requests(store_id: UUID) -> List[RefundRequest]:
        """
        List all refund requests for a store.
        """
        with Session(engine) as session:
            return session.query(RefundRequest).filter(
                RefundRequest.store_id == store_id
            ).order_by(RefundRequest.created_at.desc()).all()

    @staticmethod
    async def list_pending_admin_refunds() -> List[RefundRequest]:
        """
        List all refund requests pending admin review.
        """
        with Session(engine) as session:
            return session.query(RefundRequest).filter(
                RefundRequest.eligibility_status == "manual_review",
                RefundRequest.status == "pending"
            ).order_by(RefundRequest.created_at.asc()).all()

    @staticmethod
    async def cancel_refund_request(refund_id: UUID, store_id: UUID) -> bool:
        """
        Cancel a pending refund request.
        """
        with Session(engine) as session:
            refund = session.query(RefundRequest).filter(
                RefundRequest.id == refund_id,
                RefundRequest.store_id == store_id
            ).first()
            
            if not refund:
                return False
            
            if refund.status not in ["pending", "pending_review"]:
                logger.warning(f"Cannot cancel refund {refund_id} with status {refund.status}")
                return False
            
            refund.status = "cancelled"
            session.commit()
            return True

    @staticmethod
    async def _send_refund_confirmation_email(refund: RefundRequest, store: Store) -> None:
        """
        Send refund confirmation email to merchant using existing campaign email infrastructure.
        Follows the same pattern as cart_abandonment emails with mobile-responsive templates.
        Sets reply-to header for merchant responses.
        """
        try:
            store_email = getattr(store, 'email', None) or getattr(store, 'shop_email', None)
            if not store_email:
                logger.warning(f"No email found for store {store.id}")
                return
            
            # Import existing services
            from app.services.enhanced_ai_agent import enhanced_ai_agent_service
            
            # Prepare variables for template
            variables = {
                'store_name': getattr(store, 'name', 'Your Store'),
                'refund_amount': str(refund.amount_approved or refund.amount_requested),
                'currency': refund.currency,
                'credit_id': refund.shopify_credit_id or 'N/A',
                'refund_id': str(refund.id),
                'processed_at': refund.processed_at.strftime('%Y-%m-%d %H:%M UTC') if refund.processed_at else 'N/A'
            }
            
            # Get template (hardcoded 'professional' as it's the only brand voice in DB)
            template = await enhanced_ai_agent_service._get_content_template(
                campaign_type='refund_confirmation',
                brand_voice='professional'
            )
            
            if not template:
                logger.error("Refund confirmation template not found")
                return
            
            # Fill template with variables
            subject = enhanced_ai_agent_service._fill_template(template['subject_tpl'], variables)
            body = enhanced_ai_agent_service._fill_template(template['body_tpl'], variables)
            
            # Send email using email service directly (supports reply-to)
            email_service = EmailService()
            send_result = await email_service.send_email(
                from_email=settings.DEFAULT_FROM_EMAIL,
                to_emails=store_email,
                subject=subject,
                content=body,
                reply_to='support@yonamark.com'
            )
            
            # Log result
            if send_result.get('status') == 'success':
                logger.info(f"Refund confirmation email sent to {store_email}")
            else:
                logger.error(f"Failed to send refund confirmation: {send_result.get('message')}")
                
        except Exception as e:
            logger.error(f"Error sending refund confirmation email: {e}")

    @staticmethod
    async def _send_refund_rejection_email(refund: RefundRequest, store: Store, rejection_reason: str) -> None:
        """
        Send refund rejection email to merchant using existing campaign email infrastructure.
        Follows the same pattern as cart_abandonment emails with mobile-responsive templates.
        Sets reply-to header for merchant responses.
        """
        try:
            store_email = getattr(store, 'email', None) or getattr(store, 'shop_email', None)
            if not store_email:
                logger.warning(f"No email found for store {store.id}")
                return
            
            # Import existing services
            from app.services.enhanced_ai_agent import enhanced_ai_agent_service
            
            # Prepare variables
            variables = {
                'store_name': getattr(store, 'name', 'Your Store'),
                'refund_amount': str(refund.amount_requested),
                'currency': refund.currency,
                'invoice_id': str(refund.invoice_id),
                'rejection_reason': rejection_reason,
                'refund_id': str(refund.id),
                'reviewed_at': refund.reviewed_at.strftime('%Y-%m-%d %H:%M UTC') if refund.reviewed_at else 'N/A'
            }
            
            # Get template (hardcoded 'professional' as it's the only brand voice in DB)
            template = await enhanced_ai_agent_service._get_content_template(
                campaign_type='refund_rejection',
                brand_voice='professional'
            )
            
            if not template:
                logger.error("Refund rejection template not found")
                return
            
            # Fill template
            subject = enhanced_ai_agent_service._fill_template(template['subject_tpl'], variables)
            body = enhanced_ai_agent_service._fill_template(template['body_tpl'], variables)
            
            # Send email using email service directly (supports reply-to)
            email_service = EmailService()
            send_result = await email_service.send_email(
                from_email=settings.DEFAULT_FROM_EMAIL,
                to_emails=store_email,
                subject=subject,
                content=body,
                reply_to='support@yonamark.com'
            )
            
            if send_result.get('status') == 'success':
                logger.info(f"Refund rejection email sent to {store_email}")
            else:
                logger.error(f"Failed to send refund rejection: {send_result.get('message')}")
                
        except Exception as e:
            logger.error(f"Error sending refund rejection email: {e}")

    @staticmethod
    async def _notify_admin_credit_failure(refund: RefundRequest, error: str) -> None:
        """
        Notify admin when app credit creation fails.
        Sends email to admin@yonamark.com for manual action.
        """
        try:
            # Log the issue
            logger.warning(f"Admin action required: Credit creation failed for refund {refund.id}. Error: {error}")
            logger.warning(f"Manual refund required via Partner Dashboard for store {refund.store_id}")
            
            # Send email notification to admin
            email_service = EmailService()
            
            subject = f"[ACTION REQUIRED] Refund Credit Failed - Store {refund.store_id}"
            
            html_content = f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #dc2626;">Refund Credit Creation Failed</h2>
                
                <div style="background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 15px; margin: 20px 0;">
                    <p style="margin: 0; color: #991b1b;"><strong>Action Required:</strong> Manual refund needed via Shopify Partner Dashboard</p>
                </div>
                
                <h3 style="margin-top: 25px;">Refund Details</h3>
                <table style="width: 100%; border-collapse: collapse; margin: 15px 0;">
                    <tr>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Refund ID:</td>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: bold;">{refund.id}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Store ID:</td>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: bold;">{refund.store_id}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Invoice ID:</td>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: bold;">{refund.invoice_id}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Amount:</td>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: bold;">${refund.amount_requested} {refund.currency}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Error:</td>
                        <td style="padding: 8px; border-bottom: 1px solid #eee; color: #dc2626; font-family: monospace; font-size: 12px;">{error}</td>
                    </tr>
                </table>
                
                <h3 style="margin-top: 25px;">Next Steps</h3>
                <ol style="line-height: 1.8; color: #333;">
                    <li>Log into Shopify Partner Dashboard</li>
                    <li>Find the store: {refund.store_id}</li>
                    <li>Locate the charge for invoice #{refund.invoice_id}</li>
                    <li>Process manual refund of ${refund.amount_requested} {refund.currency}</li>
                    <li>Update refund status in admin portal</li>
                </ol>
                
                <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; font-size: 12px; color: #888;">
                    <p>This is an automated notification from AI Revenue Agent.</p>
                    <p>Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</p>
                </div>
            </div>
            """
            
            result = await email_service.send_email(
                from_email=settings.DEFAULT_FROM_EMAIL,
                to_emails='admin@yonamark.com',
                subject=subject,
                content=html_content,
                reply_to='support@yonamark.com'
            )
            
            if result.get("status") == "success":
                logger.info(f"Admin notification email sent to admin@yonamark.com for refund {refund.id}")
            else:
                logger.error(f"Failed to send admin notification: {result.get('message')}")
                
        except Exception as e:
            logger.error(f"Error notifying admin: {e}")