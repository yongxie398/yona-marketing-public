"""Unsubscribe API endpoints"""
from fastapi import APIRouter, HTTPException, Request, Query, Depends
from pydantic import BaseModel
from typing import Optional, Dict
from uuid import UUID
from app.services.unsubscribe_service import UnsubscribeService
from app.services.database_service import DatabaseService
from app.services.unsubscribe_token_service import UnsubscribeTokenService
from app.core.rate_limiter import rate_limit
from app.db import get_db
from sqlalchemy.orm import Session
from sqlalchemy import text
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


class UnsubscribeRequest(BaseModel):
    customer_id: UUID
    store_id: UUID
    reason: Optional[str] = None


class UnsubscribeResponse(BaseModel):
    status: str
    message: str


class EmailPreferencesResponse(BaseModel):
    customer_id: str
    store_id: str
    cart_abandonment: bool
    browse_abandonment: bool
    post_purchase: bool
    repeat_purchase: bool
    marketing: bool
    all_marketing: bool
    unsubscribed_at: Optional[str] = None


class UpdatePreferencesRequest(BaseModel):
    cart_abandonment: Optional[bool] = None
    browse_abandonment: Optional[bool] = None
    post_purchase: Optional[bool] = None
    repeat_purchase: Optional[bool] = None
    marketing: Optional[bool] = None
    all_marketing: Optional[bool] = None


class CustomerUnsubscribeRequest(BaseModel):
    customer_id: UUID
    token: str
    reason: Optional[str] = None
    preferences: Optional[Dict[str, bool]] = None


class CustomerPreferencesResponse(BaseModel):
    email: str
    preferences: Dict[str, bool]


@router.post("/unsubscribe", response_model=UnsubscribeResponse)
async def unsubscribe(request: UnsubscribeRequest, http_request: Request):
    """
    Process unsubscribe request from customer.
    Sets all marketing preferences to False.
    """
    try:
        # Get client info for logging
        ip_address = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")
        
        success = await UnsubscribeService.process_unsubscribe(
            customer_id=request.customer_id,
            store_id=request.store_id,
            source="api",
            reason=request.reason,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if success:
            return UnsubscribeResponse(
                status="success",
                message="You have been successfully unsubscribed from marketing emails."
            )
        else:
            raise HTTPException(status_code=400, detail="Failed to process unsubscribe request")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/resubscribe", response_model=UnsubscribeResponse)
async def resubscribe(request: UnsubscribeRequest, http_request: Request):
    """
    Process resubscribe request from customer.
    Re-enables all marketing preferences.
    """
    try:
        # Get client info for logging
        ip_address = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")
        
        success = await UnsubscribeService.process_resubscribe(
            customer_id=request.customer_id,
            store_id=request.store_id,
            source="api",
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        if success:
            return UnsubscribeResponse(
                status="success",
                message="You have been successfully resubscribed to marketing emails."
            )
        else:
            raise HTTPException(status_code=400, detail="Failed to process resubscribe request")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/customers/{customer_id}/stores/{store_id}/preferences", response_model=EmailPreferencesResponse)
async def get_email_preferences(customer_id: UUID, store_id: UUID):
    """Get email preferences for a customer"""
    try:
        prefs = await UnsubscribeService.get_or_create_preferences(customer_id, store_id)
        return EmailPreferencesResponse(
            customer_id=str(prefs.customer_id),
            store_id=str(prefs.store_id),
            cart_abandonment=prefs.cart_abandonment,
            browse_abandonment=prefs.browse_abandonment,
            post_purchase=prefs.post_purchase,
            repeat_purchase=prefs.repeat_purchase,
            marketing=prefs.marketing,
            all_marketing=prefs.all_marketing,
            unsubscribed_at=prefs.unsubscribed_at.isoformat() if prefs.unsubscribed_at else None
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/customers/{customer_id}/stores/{store_id}/preferences", response_model=EmailPreferencesResponse)
async def update_email_preferences(
    customer_id: UUID,
    store_id: UUID,
    request: UpdatePreferencesRequest,
    http_request: Request
):
    """Update email preferences for a customer"""
    try:
        # Get client info for logging
        ip_address = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")
        
        # Build preferences dict from request
        preferences = {}
        if request.cart_abandonment is not None:
            preferences["cart_abandonment"] = request.cart_abandonment
        if request.browse_abandonment is not None:
            preferences["browse_abandonment"] = request.browse_abandonment
        if request.post_purchase is not None:
            preferences["post_purchase"] = request.post_purchase
        if request.repeat_purchase is not None:
            preferences["repeat_purchase"] = request.repeat_purchase
        if request.marketing is not None:
            preferences["marketing"] = request.marketing
        if request.all_marketing is not None:
            preferences["all_marketing"] = request.all_marketing
        
        prefs = await UnsubscribeService.update_preferences(
            customer_id=customer_id,
            store_id=store_id,
            preferences=preferences,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        return EmailPreferencesResponse(
            customer_id=str(prefs.customer_id),
            store_id=str(prefs.store_id),
            cart_abandonment=prefs.cart_abandonment,
            browse_abandonment=prefs.browse_abandonment,
            post_purchase=prefs.post_purchase,
            repeat_purchase=prefs.repeat_purchase,
            marketing=prefs.marketing,
            all_marketing=prefs.all_marketing,
            unsubscribed_at=prefs.unsubscribed_at.isoformat() if prefs.unsubscribed_at else None
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/can-send/{customer_id}/{store_id}/{email_type}")
async def can_send_email(customer_id: UUID, store_id: UUID, email_type: str):
    """
    Check if an email can be sent to a customer based on their preferences.
    
    Args:
        email_type: Type of email (cart_abandonment, browse_abandonment, 
                   post_purchase, repeat_purchase, marketing)
    """
    try:
        can_send = await UnsubscribeService.can_send_email(customer_id, store_id, email_type)
        return {"can_send": can_send}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Customer-based endpoints for public unsubscribe page (no App Bridge required)
# =============================================================================

@router.get("/unsubscribe/customer/{customer_id}/preferences", response_model=CustomerPreferencesResponse)
@rate_limit(max_requests=5, window_seconds=1)  # 5 requests per second
async def get_customer_preferences(
    customer_id: UUID,
    token: str = Query(..., description="Security token for validation"),
    http_request: Request = None,
    db: Session = Depends(get_db)
):
    """
    Get email preferences for a customer by customer ID.
    Used by the public unsubscribe page.
    Requires a valid security token.
    """
    try:
        try:
            token_payload = UnsubscribeTokenService.validate_token(token)
            if token_payload.get('customer_id') != str(customer_id):
                logger.warning(f"Token customer mismatch: {token_payload.get('customer_id')} != {customer_id}")
                raise HTTPException(status_code=403, detail="Invalid token for this customer")
        except ValueError as e:
            logger.warning(f"Invalid unsubscribe token: {e}")
            raise HTTPException(status_code=403, detail=f"Invalid or expired token: {str(e)}")

        customer_row = db.execute(
            text("SELECT id, store_id, email FROM customers WHERE id = :customer_id"),
            {"customer_id": str(customer_id)}
        ).fetchone()
        if not customer_row:
            raise HTTPException(status_code=404, detail="Customer not found")

        db_email = (customer_row.email or '').lower().strip()
        token_email = (token_payload.get('email') or '').lower().strip()
        if not db_email and not token_email:
            logger.warning(f"Both emails missing for customer {customer_id}")
            raise HTTPException(status_code=403, detail="Email verification failed")
        if db_email != token_email:
            logger.warning(f"Email mismatch for customer {customer_id}: db_email='{customer_row.email}' vs token_email='{token_payload.get('email')}'")

        service = UnsubscribeService(db)
        prefs = service.get_or_create_preferences(str(customer_id), str(customer_row.store_id))

        return CustomerPreferencesResponse(
            email=customer_row.email or "",
            preferences={
                "marketing": prefs.marketing,
                "cart_abandonment": prefs.cart_abandonment,
                "browse_abandonment": prefs.browse_abandonment,
                "post_purchase": prefs.post_purchase,
                "repeat_purchase": prefs.repeat_purchase,
                "all_marketing": prefs.all_marketing,
                "campaign_notifications": prefs.marketing,
                "billing_notifications": True,
                "product_updates": prefs.marketing,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting customer preferences: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/unsubscribe/customer", response_model=UnsubscribeResponse)
@rate_limit(max_requests=5, window_seconds=1)  # 5 requests per second
async def unsubscribe_customer(
    request: CustomerUnsubscribeRequest,
    http_request: Request,
    db: Session = Depends(get_db)
):
    """
    Process unsubscribe request from customer using customer ID.
    Used by the public unsubscribe page.
    Requires a valid security token.
    """
    try:
        try:
            token_payload = UnsubscribeTokenService.validate_token(request.token)
            if token_payload.get('customer_id') != str(request.customer_id):
                logger.warning(f"Token customer mismatch in unsubscribe: {token_payload.get('customer_id')} != {request.customer_id}")
                raise HTTPException(status_code=403, detail="Invalid token for this customer")
        except ValueError as e:
            logger.warning(f"Invalid unsubscribe token: {e}")
            raise HTTPException(status_code=403, detail=f"Invalid or expired token: {str(e)}")

        customer_row = db.execute(
            text("SELECT id, store_id, email FROM customers WHERE id = :customer_id"),
            {"customer_id": str(request.customer_id)}
        ).fetchone()
        if not customer_row:
            raise HTTPException(status_code=404, detail="Customer not found")

        db_email = (customer_row.email or '').lower().strip()
        token_email = (token_payload.get('email') or '').lower().strip()
        if not db_email and not token_email:
            logger.warning(f"Both emails missing for customer {request.customer_id}")
            raise HTTPException(status_code=403, detail="Email verification failed")
        if db_email != token_email:
            logger.warning(f"Email mismatch for customer {request.customer_id}: db_email='{customer_row.email}' vs token_email='{token_payload.get('email')}'")

        ip_address = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")

        service = UnsubscribeService(db)

        if request.preferences:
            preferences_data = {}

            db_columns = [
                "cart_abandonment",
                "browse_abandonment",
                "post_purchase",
                "repeat_purchase",
                "marketing",
                "all_marketing"
            ]

            for column in db_columns:
                if column in request.preferences:
                    preferences_data[column] = request.preferences[column]

            result = service.update_preferences(
                customer_id=str(request.customer_id),
                store_id=str(customer_row.store_id),
                preferences_data=preferences_data,
                source="public_unsubscribe_page",
                ip_address=ip_address,
                user_agent=user_agent
            )

            if result["status"] == "success":
                return UnsubscribeResponse(
                    status="success",
                    message="Your email preferences have been updated successfully."
                )
            else:
                raise HTTPException(status_code=400, detail=result["message"])
        else:
            result = service.unsubscribe_customer(
                customer_id=str(request.customer_id),
                store_id=str(customer_row.store_id),
                source="public_unsubscribe_page",
                reason=request.reason,
                ip_address=ip_address,
                user_agent=user_agent
            )

            if result["status"] == "success":
                return UnsubscribeResponse(
                    status="success",
                    message="You have been successfully unsubscribed from all marketing emails."
                )
            else:
                raise HTTPException(status_code=400, detail=result["message"])

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/resubscribe/customer", response_model=UnsubscribeResponse)
@rate_limit(max_requests=5, window_seconds=1)
async def resubscribe_customer(
    request: CustomerUnsubscribeRequest,
    http_request: Request,
    db: Session = Depends(get_db)
):
    """
    Process resubscribe request from customer using customer ID.
    Used by the public unsubscribe page.
    Requires a valid security token.
    """
    try:
        try:
            token_payload = UnsubscribeTokenService.validate_token(request.token)
            if token_payload.get('customer_id') != str(request.customer_id):
                logger.warning(f"Token customer mismatch in resubscribe: {token_payload.get('customer_id')} != {request.customer_id}")
                raise HTTPException(status_code=403, detail="Invalid token for this customer")
        except ValueError as e:
            logger.warning(f"Invalid resubscribe token: {e}")
            raise HTTPException(status_code=403, detail=f"Invalid or expired token: {str(e)}")

        customer_row = db.execute(
            text("SELECT id, store_id, email FROM customers WHERE id = :customer_id"),
            {"customer_id": str(request.customer_id)}
        ).fetchone()
        if not customer_row:
            raise HTTPException(status_code=404, detail="Customer not found")

        db_email = (customer_row.email or '').lower().strip()
        token_email = (token_payload.get('email') or '').lower().strip()
        if not db_email and not token_email:
            logger.warning(f"Both emails missing for customer {request.customer_id}")
            raise HTTPException(status_code=403, detail="Email verification failed")
        if db_email != token_email:
            logger.warning(f"Email mismatch for customer {request.customer_id}: db_email='{customer_row.email}' vs token_email='{token_payload.get('email')}'")

        ip_address = http_request.client.host if http_request.client else None
        user_agent = http_request.headers.get("user-agent")

        service = UnsubscribeService(db)

        result = service.resubscribe_customer(
            customer_id=str(request.customer_id),
            store_id=str(customer_row.store_id),
            source="public_unsubscribe_page",
            ip_address=ip_address,
            user_agent=user_agent
        )

        if result["status"] == "success":
            return UnsubscribeResponse(
                status="success",
                message="You have been successfully resubscribed to marketing emails."
            )
        else:
            raise HTTPException(status_code=400, detail=result["message"])

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
