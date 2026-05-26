"""
Tracking Redirect Endpoint for Click Tracking

This endpoint handles:
1. Validating tracking tokens
2. Logging click events
3. Updating message status
4. Redirecting to original URL with UTM parameters

Flow:
GET /r/{token}
  → Validate token (HMAC signature, expiration)
  → Log click event to database
  → Update message.clicked_at
  → 302 Redirect to original_url?utm_source=...
"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from datetime import datetime, timezone
from uuid import UUID
import logging

from app.services.tracking_token_service import TrackingTokenService, tracking_token_service
from app.services.database_service import DatabaseService
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tracking"])


class ClickLogger:
    """Service for logging click events to database"""
    
    @staticmethod
    async def log_click(
        store_id: str,
        customer_id: str,
        message_id: str,
        campaign_type: str,
        request: Request
    ) -> bool:
        """
        Log a click event to the database.
        
        Args:
            store_id: UUID of the store
            customer_id: UUID of the customer
            message_id: UUID of the message
            campaign_type: Type of campaign
            request: FastAPI request object for IP/user agent
            
        Returns:
            True if logged successfully, False otherwise
        """
        try:
            with Session(engine) as session:
                now = datetime.now(timezone.utc)
                
                result = session.execute(
                    text("""
                        UPDATE messages 
                        SET clicked_at = :clicked_at,
                            status = 'clicked'
                        WHERE id = :message_id
                        RETURNING id
                    """),
                    {
                        "clicked_at": now,
                        "message_id": str(message_id)
                    }
                )
                # Fetch results BEFORE committing (cursor will be closed after commit)
                updated = result.fetchone()
                session.commit()
                
                if updated:
                    logger.info(f"Click logged for message {message_id}")
                    
                    event_result = session.execute(
                        text("""
                            INSERT INTO events (store_id, customer_id, event_type, occurred_at, payload, created_at)
                            VALUES (:store_id, :customer_id, 'email_clicked', :occurred_at, :payload, NOW())
                            RETURNING id
                        """),
                        {
                            "store_id": str(store_id),
                            "customer_id": str(customer_id),
                            "occurred_at": now,
                            "payload": f'{{"message_id": "{message_id}", "campaign_type": "{campaign_type}", "ip": "{request.client.host if request.client else "unknown"}"}}'
                        }
                    )
                    # Fetch results BEFORE committing (cursor will be closed after commit)
                    event_row = event_result.fetchone()
                    session.commit()
                    
                    return True
                else:
                    logger.warning(f"Message {message_id} not found for click logging")
                    return False
                    
        except Exception as e:
            logger.error(f"Error logging click: {e}")
            return False
    
    @staticmethod
    async def get_last_click(customer_id: str) -> dict:
        """
        Get the last click for a customer.
        
        Args:
            customer_id: UUID of the customer
            
        Returns:
            Dict with last click info or None
        """
        try:
            with Session(engine) as session:
                result = session.execute(
                    text("""
                        SELECT m.id as message_id, m.clicked_at, m.decision_id
                        FROM messages m
                        WHERE m.customer_id = :customer_id
                          AND m.clicked_at IS NOT NULL
                        ORDER BY m.clicked_at DESC
                        LIMIT 1
                    """),
                    {"customer_id": str(customer_id)}
                )
                row = result.fetchone()
                if row:
                    return {
                        "message_id": str(row[0]),
                        "clicked_at": row[1],
                        "decision_id": str(row[2]) if row[2] else None
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting last click: {e}")
            return None


@router.get("/r/{token}")
async def track_and_redirect(token: str, request: Request):
    """
    Track email click and redirect to original URL.
    
    This endpoint:
    1. Validates the tracking token (signature + expiration)
    2. Logs the click event
    3. Redirects to the original URL with UTM parameters
    
    Args:
        token: The tracking token from the email link
        
    Returns:
        302 Redirect to the original URL with UTM parameters
    """
    logger.info(f"Received tracking request with token: {token[:50]}...")
    
    payload = tracking_token_service.validate_token(token)
    
    if not payload:
        # Token validation failed - debug why
        logger.error(f"Token validation failed for: {token[:50]}...")
        
        try:
            parts = token.split('.')
            logger.info(f"Token parts count: {len(parts)}")
            
            if len(parts) == 2:
                encoded_payload, signature = parts
                import base64
                import json
                
                # Decode payload without verification
                padding = 4 - len(encoded_payload) % 4
                if padding != 4:
                    encoded_payload_padded = encoded_payload + '=' * padding
                else:
                    encoded_payload_padded = encoded_payload
                    
                payload_json = base64.urlsafe_b64decode(encoded_payload_padded)
                payload_dict = json.loads(payload_json)
                
                logger.info(f"Token payload (without sig verify): {payload_dict}")
                logger.info(f"Current time: {datetime.now(timezone.utc).timestamp()}")
                logger.info(f"Token exp: {payload_dict.get('exp')}")
                logger.info(f"Is expired: {datetime.now(timezone.utc).timestamp() > payload_dict.get('exp', 0)}")
                
                # Try signature verification manually to see if it fails
                from app.services.tracking_token_service import TrackingTokenService
                sig_valid = TrackingTokenService._verify_signature(encoded_payload, signature)
                logger.info(f"Signature valid: {sig_valid}")
                
                # Extract fallback URL
                original_url = payload_dict.get('original_url', '')
                if original_url:
                    from urllib.parse import urlparse
                    parsed = urlparse(original_url)
                    fallback_url = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else "https://yona-test-store.myshopify.com"
                else:
                    fallback_url = "https://yona-test-store.myshopify.com"
                    
                logger.warning(f"Token invalid, redirecting to fallback: {fallback_url}")
                return RedirectResponse(url=fallback_url, status_code=302)
        except Exception as e:
            logger.error(f"Error debugging token: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
        
        # Ultimate fallback
        logger.error(f"Token completely invalid, redirecting to default homepage")
        return RedirectResponse(url="https://yona-test-store.myshopify.com", status_code=302)
    
    await ClickLogger.log_click(
        store_id=payload.store_id,
        customer_id=payload.customer_id,
        message_id=payload.message_id,
        campaign_type=payload.campaign_type,
        request=request
    )
    
    redirect_url = tracking_token_service.generate_utm_url(
        original_url=payload.original_url,
        campaign_type=payload.campaign_type,
        message_id=payload.message_id
    )
    
    # Debug: Log the actual redirect URL details
    logger.info(f"Original URL from token: {payload.original_url}")
    logger.info(f"Generated redirect URL: {redirect_url}")
    
    # Strip any accidental whitespace or backticks that might have been added
    clean_redirect_url = redirect_url.strip().strip('`').strip()
    if clean_redirect_url != redirect_url:
        logger.warning(f"URL had whitespace/backticks! Cleaned: {clean_redirect_url}")
        redirect_url = clean_redirect_url
    
    logger.info(f"Final redirect URL: {redirect_url}")
    
    return RedirectResponse(url=redirect_url, status_code=302)


@router.get("/r/test/{token}")
async def test_token_validation(token: str):
    """
    Test endpoint for token validation (development only).
    
    Returns token payload without redirecting.
    """
    payload = tracking_token_service.validate_token(token)
    
    if not payload:
        return {"valid": False, "error": "Invalid or expired token"}
    
    return {
        "valid": True,
        "payload": {
            "store_id": payload.store_id,
            "customer_id": payload.customer_id,
            "message_id": payload.message_id,
            "campaign_type": payload.campaign_type,
            "original_url": payload.original_url,
            "exp": payload.exp,
            "expires_at": datetime.fromtimestamp(payload.exp).isoformat()
        }
    }
