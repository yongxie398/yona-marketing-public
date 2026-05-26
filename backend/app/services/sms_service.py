import logging
import os
from typing import Dict, Any, Optional
from app.core.config import settings

# Set up logging
logger = logging.getLogger(__name__)

# Try to import Twilio libraries
try:
    from twilio.rest import Client
    TWILIO_AVAILABLE = True
except ImportError:
    Client = None
    TWILIO_AVAILABLE = False
    logger.warning("Twilio library not installed. SMS service will use simulated sending.")

class SMSService:
    def __init__(self):
        self.client = None
        self.enabled = False
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize Twilio client if credentials are available"""
        if not TWILIO_AVAILABLE:
            logger.warning("Twilio library not installed. SMS service will use simulated sending.")
            self.enabled = False
            return
            
        if settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN:
            try:
                # Create Twilio client
                self.client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
                self.enabled = True
                logger.info("Twilio client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize Twilio client: {e}")
                self.enabled = False
        else:
            logger.warning("Twilio credentials not found. SMS service will use simulated sending.")
            self.enabled = False
    
    def send_sms(self, to_phone: str, message: str, from_phone: Optional[str] = None) -> Dict[str, Any]:
        """
        Send an SMS using Twilio API
        
        Args:
            to_phone: Recipient phone number
            message: SMS content
            from_phone: Sender phone number (optional, uses default if not provided)
            
        Returns:
            Dict with status and message details
        """
        if not self.enabled or not TWILIO_AVAILABLE:
            # Simulate SMS sending if Twilio is not configured
            logger.info(f"Simulating SMS send: to {to_phone}")
            return {
                "status": "success",
                "message": "SMS sent successfully (simulated)",
                "message_id": "simulated_message_id"
            }
        
        # This check is to satisfy the type checker
        if self.client is None:
            return {
                "status": "error",
                "message": "Twilio client not properly initialized"
            }
        
        try:
            # Use provided from_phone or default from settings
            from_number = from_phone or settings.TWILIO_PHONE_NUMBER
            
            if not from_number:
                return {
                    "status": "error",
                    "message": "No sender phone number configured. Please set TWILIO_PHONE_NUMBER in your .env file."
                }
            
            # Send the SMS
            twilio_message = self.client.messages.create(
                body=message,
                from_=from_number,
                to=to_phone
            )
            
            logger.info(f"SMS sent successfully. Message SID: {twilio_message.sid}")
            return {
                "status": "success",
                "message": "SMS sent successfully",
                "message_id": twilio_message.sid,
                "provider_response": twilio_message.status
            }
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Failed to send SMS: {error_msg}")
            
            # Provide more specific error messages for common Twilio issues
            if "21606" in error_msg:
                enhanced_error = (
                    "Twilio Error 21606: The 'From' phone number is not valid for this destination. "
                    "Please check that: "
                    "1. Your TWILIO_PHONE_NUMBER in .env is a valid Twilio number you own "
                    "2. The number is properly formatted (e.g., +1234567890) "
                    "3. If using a trial account, you can only send to verified numbers "
                    "4. The destination number is valid and properly formatted"
                )
                return {
                    "status": "error",
                    "message": enhanced_error,
                    "error_details": error_msg
                }
            elif "20003" in error_msg:
                return {
                    "status": "error",
                    "message": "Twilio authentication error. Please check your TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in .env",
                    "error_details": error_msg
                }
            else:
                return {
                    "status": "error",
                    "message": f"Failed to send SMS: {error_msg}",
                    "error_details": error_msg
                }
    
    def is_enabled(self) -> bool:
        """Check if Twilio SMS service is enabled"""
        return self.enabled and TWILIO_AVAILABLE

# Singleton instance
sms_service = SMSService()