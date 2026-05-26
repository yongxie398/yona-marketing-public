"""Unsubscribe service with compliance logging"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.email_preference import EmailPreference, UnsubscribeLog
from app.services.unsubscribe_token_service import UnsubscribeTokenService
from app.services.database_service import DatabaseService

logger = logging.getLogger(__name__)


class UnsubscribeService:
    """Service for managing unsubscribe functionality and compliance logging"""
    
    def __init__(self, db: Session = None):
        self.db = db
    
    def generate_unsubscribe_token(self, customer_id: str, store_id: str) -> str:
        """Generate a unique unsubscribe token for a customer"""
        # Create a token that includes customer and store info
        # In production, this should be encrypted or stored in a tokens table
        token_data = f"{customer_id}:{store_id}:{uuid.uuid4()}"
        return token_data
    
    def parse_unsubscribe_token(self, token: str) -> Optional[Dict[str, str]]:
        """Parse an unsubscribe token to get customer and store IDs"""
        try:
            parts = token.split(":")
            if len(parts) >= 2:
                return {
                    "customer_id": parts[0],
                    "store_id": parts[1]
                }
            return None
        except Exception as e:
            logger.error(f"Failed to parse unsubscribe token: {e}")
            return None
    
    def get_or_create_preferences(self, customer_id: str, store_id: str) -> EmailPreference:
        """Get or create email preferences for a customer"""
        preferences = self.db.query(EmailPreference).filter(
            EmailPreference.customer_id == customer_id,
            EmailPreference.store_id == store_id
        ).first()
        
        if not preferences:
            preferences = EmailPreference(
                customer_id=customer_id,
                store_id=store_id
            )
            self.db.add(preferences)
            self.db.commit()
            self.db.refresh(preferences)
        
        return preferences
    
    def unsubscribe_customer(
        self, 
        customer_id: str, 
        store_id: str, 
        source: str = "email_link",
        reason: str = None,
        ip_address: str = None,
        user_agent: str = None
    ) -> Dict[str, Any]:
        """Unsubscribe a customer and log the event"""
        try:
            # Get current preferences
            preferences = self.get_or_create_preferences(customer_id, store_id)
            
            # Store previous state for logging
            previous_state = {
                "all_marketing": preferences.all_marketing,
                "cart_abandonment": preferences.cart_abandonment,
                "browse_abandonment": preferences.browse_abandonment,
                "post_purchase": preferences.post_purchase,
                "repeat_purchase": preferences.repeat_purchase,
                "marketing": preferences.marketing
            }
            
            # Update preferences
            preferences.all_marketing = False
            preferences.cart_abandonment = False
            preferences.browse_abandonment = False
            preferences.repeat_purchase = False
            preferences.marketing = False
            preferences.unsubscribed_at = datetime.now(timezone.utc)
            preferences.unsubscribe_reason = reason
            preferences.unsubscribe_source = source

            new_state = {
                "all_marketing": False,
                "cart_abandonment": False,
                "browse_abandonment": False,
                "post_purchase": preferences.post_purchase,
                "repeat_purchase": False,
                "marketing": False
            }

            self._log_unsubscribe_event(
                customer_id=customer_id,
                store_id=store_id,
                action="unsubscribe",
                source=source,
                ip_address=ip_address,
                user_agent=user_agent,
                previous_preferences=previous_state,
                new_preferences=new_state,
                reason=reason
            )

            self.db.commit()

            logger.info(f"Customer {customer_id} unsubscribed from store {store_id}")
            
            return {
                "status": "success",
                "message": "Successfully unsubscribed",
                "preferences": new_state
            }
            
        except Exception as e:
            logger.error(f"Failed to unsubscribe customer: {e}")
            self.db.rollback()
            return {
                "status": "error",
                "message": f"Failed to unsubscribe: {str(e)}"
            }
    
    def resubscribe_customer(
        self,
        customer_id: str,
        store_id: str,
        source: str = "preferences_page",
        ip_address: str = None,
        user_agent: str = None
    ) -> Dict[str, Any]:
        """Resubscribe a customer and log the event"""
        try:
            # Get current preferences
            preferences = self.get_or_create_preferences(customer_id, store_id)
            
            # Store previous state for logging
            previous_state = {
                "all_marketing": preferences.all_marketing,
                "cart_abandonment": preferences.cart_abandonment,
                "browse_abandonment": preferences.browse_abandonment,
                "post_purchase": preferences.post_purchase,
                "repeat_purchase": preferences.repeat_purchase,
                "marketing": preferences.marketing
            }
            
            # Update preferences
            preferences.all_marketing = True
            preferences.cart_abandonment = True
            preferences.browse_abandonment = True
            preferences.post_purchase = True
            preferences.repeat_purchase = True
            preferences.marketing = True
            preferences.unsubscribed_at = None
            preferences.unsubscribe_reason = None

            new_state = {
                "all_marketing": True,
                "cart_abandonment": True,
                "browse_abandonment": True,
                "post_purchase": True,
                "repeat_purchase": True,
                "marketing": True
            }

            self._log_unsubscribe_event(
                customer_id=customer_id,
                store_id=store_id,
                action="resubscribe",
                source=source,
                ip_address=ip_address,
                user_agent=user_agent,
                previous_preferences=previous_state,
                new_preferences=new_state
            )

            self.db.commit()

            logger.info(f"Customer {customer_id} resubscribed to store {store_id}")
            
            return {
                "status": "success",
                "message": "Successfully resubscribed",
                "preferences": new_state
            }
            
        except Exception as e:
            logger.error(f"Failed to resubscribe customer: {e}")
            self.db.rollback()
            return {
                "status": "error",
                "message": f"Failed to resubscribe: {str(e)}"
            }
    
    def update_preferences(
        self,
        customer_id: str,
        store_id: str,
        preferences_data: Dict[str, bool],
        source: str = "preferences_page",
        ip_address: str = None,
        user_agent: str = None
    ) -> Dict[str, Any]:
        """Update email preferences and log the change"""
        try:
            # Get current preferences
            preferences = self.get_or_create_preferences(customer_id, store_id)
            
            # Store previous state for logging
            previous_state = {
                "all_marketing": preferences.all_marketing,
                "cart_abandonment": preferences.cart_abandonment,
                "browse_abandonment": preferences.browse_abandonment,
                "post_purchase": preferences.post_purchase,
                "repeat_purchase": preferences.repeat_purchase,
                "marketing": preferences.marketing
            }
            
            # Update preferences
            if "all_marketing" in preferences_data:
                preferences.all_marketing = preferences_data["all_marketing"]
            if "cart_abandonment" in preferences_data:
                preferences.cart_abandonment = preferences_data["cart_abandonment"]
            if "browse_abandonment" in preferences_data:
                preferences.browse_abandonment = preferences_data["browse_abandonment"]
            if "post_purchase" in preferences_data:
                preferences.post_purchase = preferences_data["post_purchase"]
            if "repeat_purchase" in preferences_data:
                preferences.repeat_purchase = preferences_data["repeat_purchase"]
            if "marketing" in preferences_data:
                preferences.marketing = preferences_data["marketing"]
            
            # If all_marketing is False, set unsubscribed_at
            if not preferences.all_marketing:
                preferences.unsubscribed_at = datetime.now(timezone.utc)
            else:
                preferences.unsubscribed_at = None

            new_state = {
                "all_marketing": preferences.all_marketing,
                "cart_abandonment": preferences.cart_abandonment,
                "browse_abandonment": preferences.browse_abandonment,
                "post_purchase": preferences.post_purchase,
                "repeat_purchase": preferences.repeat_purchase,
                "marketing": preferences.marketing
            }

            self._log_unsubscribe_event(
                customer_id=customer_id,
                store_id=store_id,
                action="preference_update",
                source=source,
                ip_address=ip_address,
                user_agent=user_agent,
                previous_preferences=previous_state,
                new_preferences=new_state
            )

            self.db.commit()

            logger.info(f"Updated preferences for customer {customer_id}")
            
            return {
                "status": "success",
                "message": "Preferences updated successfully",
                "preferences": new_state
            }
            
        except Exception as e:
            logger.error(f"Failed to update preferences: {e}")
            self.db.rollback()
            return {
                "status": "error",
                "message": f"Failed to update preferences: {str(e)}"
            }
    
    def _log_unsubscribe_event(
        self,
        customer_id: str,
        store_id: str,
        action: str,
        source: str,
        ip_address: str = None,
        user_agent: str = None,
        previous_preferences: Dict = None,
        new_preferences: Dict = None,
        reason: str = None
    ):
        """Log an unsubscribe event for compliance (caller must commit)"""
        import json

        log_entry = UnsubscribeLog(
            customer_id=customer_id,
            store_id=store_id,
            action=action,
            source=source,
            ip_address=ip_address,
            user_agent=user_agent,
            previous_preferences=json.dumps(previous_preferences) if previous_preferences else None,
            new_preferences=json.dumps(new_preferences) if new_preferences else None,
            reason=reason
        )

        self.db.add(log_entry)
    
    def get_unsubscribe_logs(
        self,
        customer_id: str = None,
        store_id: str = None,
        start_date: datetime = None,
        end_date: datetime = None,
        limit: int = 100
    ) -> list:
        """Get unsubscribe logs for compliance auditing"""
        query = self.db.query(UnsubscribeLog)
        
        if customer_id:
            query = query.filter(UnsubscribeLog.customer_id == customer_id)
        if store_id:
            query = query.filter(UnsubscribeLog.store_id == store_id)
        if start_date:
            query = query.filter(UnsubscribeLog.created_at >= start_date)
        if end_date:
            query = query.filter(UnsubscribeLog.created_at <= end_date)
        
        return query.order_by(UnsubscribeLog.created_at.desc()).limit(limit).all()
    
    async def generate_unsubscribe_url(self, customer_id: str, store_id: str, base_url: str) -> str:
        """Generate an unsubscribe URL for email footers"""
        customer = await DatabaseService.get_customer(UUID(customer_id)) if customer_id else None
        customer_email = customer.email if customer else ""

        if customer_id and customer_email:
            try:
                token = UnsubscribeTokenService.generate_token(
                    customer_id=UUID(customer_id),
                    email=customer_email
                )
                return f"{base_url}/unsubscribe?customer={customer_id}&token={token}"
            except Exception as e:
                logger.warning(f"Failed to generate JWT unsubscribe token: {e}")

        token = self.generate_unsubscribe_token(customer_id, store_id)
        return f"{base_url}/unsubscribe?customer={customer_id}&token={token}"

    async def generate_preferences_url(self, customer_id: str, store_id: str, base_url: str) -> str:
        """Generate an email preferences URL for email footers"""
        customer = await DatabaseService.get_customer(UUID(customer_id)) if customer_id else None
        customer_email = customer.email if customer else ""

        if customer_id and customer_email:
            try:
                token = UnsubscribeTokenService.generate_token(
                    customer_id=UUID(customer_id),
                    email=customer_email
                )
                return f"{base_url}/settings/email?customer={customer_id}&token={token}"
            except Exception as e:
                logger.warning(f"Failed to generate JWT preferences token: {e}")

        token = self.generate_unsubscribe_token(customer_id, store_id)
        return f"{base_url}/settings/email?customer={customer_id}&token={token}"


# Singleton instance
def get_unsubscribe_service(db: Session = None):
    """Get or create unsubscribe service instance"""
    if db is None:
        db = next(get_db())
    return UnsubscribeService(db)
