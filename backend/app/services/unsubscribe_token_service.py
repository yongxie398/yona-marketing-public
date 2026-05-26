"""Token service for unsubscribe URL security"""
import jwt
from datetime import datetime, timezone, timedelta
from uuid import UUID
from app.core.config import settings


class UnsubscribeTokenService:
    """Service for generating and validating unsubscribe tokens"""
    
    @staticmethod
    def generate_token(customer_id: UUID, email: str, expires_in_hours: int = 168) -> str:
        """
        Generate a signed JWT token for unsubscribe URL
        
        Args:
            customer_id: The customer's UUID
            email: The customer's email address
            expires_in_hours: Token expiration time (default 7 days)
            
        Returns:
            Signed JWT token
        """
        payload = {
            'customer_id': str(customer_id),
            'email': email.lower().strip() if email else email,
            'exp': datetime.now(timezone.utc) + timedelta(hours=expires_in_hours),
            'iat': datetime.now(timezone.utc),
            'type': 'unsubscribe'
        }
        
        secret_key = getattr(settings, 'SECRET_KEY', None)
        if not secret_key:
            raise ValueError("SECRET_KEY must be configured for token generation")
        
        return jwt.encode(payload, secret_key, algorithm='HS256')
    
    @staticmethod
    def validate_token(token: str) -> dict:
        """
        Validate an unsubscribe token
        
        Args:
            token: The JWT token to validate
            
        Returns:
            Decoded token payload
            
        Raises:
            ValueError: If token is invalid or expired
        """
        try:
            secret_key = getattr(settings, 'SECRET_KEY', None)
            if not secret_key:
                raise ValueError("SECRET_KEY must be configured for token validation")
            payload = jwt.decode(token, secret_key, algorithms=['HS256'])
            
            # Verify token type
            if payload.get('type') != 'unsubscribe':
                raise ValueError("Invalid token type")
            
            return payload
            
        except jwt.ExpiredSignatureError:
            raise ValueError("Token has expired")
        except jwt.InvalidTokenError:
            raise ValueError("Invalid token")
    
    @staticmethod
    def generate_unsubscribe_url(customer_id: UUID, email: str, base_url: str) -> str:
        """
        Generate a complete unsubscribe URL with token
        
        Args:
            customer_id: The customer's UUID
            email: The customer's email address
            base_url: The base URL for the unsubscribe page
            
        Returns:
            Complete unsubscribe URL with token
        """
        token = UnsubscribeTokenService.generate_token(customer_id, email)
        return f"{base_url}/unsubscribe?customer={customer_id}&token={token}"
