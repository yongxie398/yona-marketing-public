"""
Tracking Token Service for Click Tracking and Attribution

This service handles:
- Generation of signed tracking tokens for email links
- Validation and decoding of tracking tokens
- Security (HMAC signing, expiration)

The token flow:
1. Email is generated with product links
2. Links are transformed to tracking URLs: yourapp.com/r/{token}
3. Customer clicks link
4. Token is validated and decoded
5. Click is logged
6. Customer is redirected to original URL with UTM parameters
"""

import hmac
import hashlib
import base64
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from uuid import UUID
from pydantic import BaseModel, validator
from app.core.config import settings

logger = logging.getLogger(__name__)


class TrackingTokenPayload(BaseModel):
    """Payload structure for tracking tokens"""
    store_id: str
    customer_id: str
    message_id: str
    campaign_type: str
    original_url: str
    exp: int  # Unix timestamp for expiration
    
    class Config:
        json_encoders = {
            UUID: lambda v: str(v)
        }


class TrackingTokenData(BaseModel):
    """Data needed to generate a tracking token"""
    store_id: UUID
    customer_id: UUID
    message_id: UUID
    campaign_type: str
    original_url: str


class TrackingTokenService:
    """
    Service for generating and validating tracking tokens.
    
    Uses HMAC-SHA256 for signing tokens to ensure they cannot be forged.
    Tokens expire after 7 days (configurable) to match attribution window.
    """
    
    @staticmethod
    def _get_secret_key() -> bytes:
        """Get the secret key for HMAC signing"""
        return settings.TRACKING_TOKEN_SECRET.encode('utf-8')
    
    @staticmethod
    def _encode_payload(payload: Dict[str, Any]) -> str:
        """Encode payload to base64"""
        json_str = json.dumps(payload, separators=(',', ':'))
        return base64.urlsafe_b64encode(json_str.encode('utf-8')).decode('utf-8')
    
    @staticmethod
    def _decode_payload(encoded: str) -> Optional[Dict[str, Any]]:
        """Decode payload from base64"""
        try:
            json_str = base64.urlsafe_b64decode(encoded.encode('utf-8')).decode('utf-8')
            return json.loads(json_str)
        except Exception:
            return None
    
    @staticmethod
    def _generate_signature(payload: str) -> str:
        """Generate HMAC-SHA256 signature for payload"""
        secret = TrackingTokenService._get_secret_key()
        signature = hmac.new(secret, payload.encode('utf-8'), hashlib.sha256)
        return base64.urlsafe_b64encode(signature.digest()).decode('utf-8')
    
    @staticmethod
    def _verify_signature(payload: str, signature: str) -> bool:
        """Verify HMAC signature matches"""
        expected_signature = TrackingTokenService._generate_signature(payload)
        return hmac.compare_digest(signature, expected_signature)
    
    @classmethod
    def generate_token(
        cls,
        store_id: UUID,
        customer_id: UUID,
        message_id: UUID,
        campaign_type: str,
        original_url: str,
        expiration_days: Optional[int] = None
    ) -> str:
        """
        Generate a signed tracking token.
        
        Args:
            store_id: UUID of the store
            customer_id: UUID of the customer
            message_id: UUID of the message being sent
            campaign_type: Type of campaign (e.g., 'cart_abandonment')
            original_url: The original URL to redirect to
            expiration_days: Days until token expires (default from settings)
            
        Returns:
            Signed token string in format: {payload}.{signature}
        """
        if expiration_days is None:
            expiration_days = settings.TRACKING_TOKEN_EXPIRATION_DAYS
        
        expiration = datetime.now(timezone.utc) + timedelta(days=expiration_days)
        
        payload = {
            "store_id": str(store_id),
            "customer_id": str(customer_id),
            "message_id": str(message_id),
            "campaign_type": campaign_type,
            "original_url": original_url,
            "exp": int(expiration.timestamp())
        }
        
        logger.info(f"Generating token with original_url: {original_url}")
        
        encoded_payload = cls._encode_payload(payload)
        
        # Verify encoding/decoding
        decoded = cls._decode_payload(encoded_payload)
        if decoded:
            logger.info(f"Verified encoded URL: {decoded.get('original_url')}")
        signature = cls._generate_signature(encoded_payload)
        
        return f"{encoded_payload}.{signature}"
    
    @classmethod
    def validate_token(cls, token: str) -> Optional[TrackingTokenPayload]:
        """
        Validate and decode a tracking token.
        
        Args:
            token: The token string to validate
            
        Returns:
            TrackingTokenPayload if valid, None if invalid or expired
        """
        try:
            parts = token.split('.')
            if len(parts) != 2:
                return None
            
            encoded_payload, signature = parts
            
            if not cls._verify_signature(encoded_payload, signature):
                return None
            
            payload_dict = cls._decode_payload(encoded_payload)
            if payload_dict is None:
                return None
            
            payload = TrackingTokenPayload(**payload_dict)
            
            if datetime.now(timezone.utc).timestamp() > payload.exp:
                return None
            
            return payload
            
        except Exception:
            return None
    
    @classmethod
    def generate_tracking_url(
        cls,
        store_id: UUID,
        customer_id: UUID,
        message_id: UUID,
        campaign_type: str,
        original_url: str
    ) -> str:
        """
        Generate a full tracking URL.
        
        Args:
            store_id: UUID of the store
            customer_id: UUID of the customer
            message_id: UUID of the message
            campaign_type: Type of campaign
            original_url: Original URL to redirect to
            
        Returns:
            Full tracking URL: {TRACKING_BASE_URL}/r/{token}
        """
        token = cls.generate_token(
            store_id=store_id,
            customer_id=customer_id,
            message_id=message_id,
            campaign_type=campaign_type,
            original_url=original_url
        )
        
        return f"{settings.TRACKING_BASE_URL}/r/{token}"
    
    @classmethod
    def generate_utm_url(
        cls,
        original_url: str,
        campaign_type: str,
        message_id: str
    ) -> str:
        """
        Generate URL with UTM parameters for analytics.
        
        Args:
            original_url: The original URL
            campaign_type: Campaign type for utm_campaign
            message_id: Message ID for utm_content
            
        Returns:
            URL with UTM parameters appended
        """
        utm_params = {
            "utm_source": "ai_revenue_agent",
            "utm_medium": "email",
            "utm_campaign": campaign_type,
            "utm_content": str(message_id)
        }
        
        separator = "&" if "?" in original_url else "?"
        utm_string = "&".join(f"{k}={v}" for k, v in utm_params.items())
        
        return f"{original_url}{separator}{utm_string}"


tracking_token_service = TrackingTokenService()
