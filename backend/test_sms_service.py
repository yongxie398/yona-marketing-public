#!/usr/bin/env python3
"""
Test script for SMS service functionality
"""

import sys
import os
from pathlib import Path

# Add the app directory to the Python path
app_path = Path(__file__).parent / "app"
sys.path.insert(0, str(app_path.parent))

def test_sms_service():
    """Test the SMS service functionality"""
    print("Testing SMS Service")
    print("=" * 30)
    
    try:
        from app.services.sms_service import sms_service
        
        print(f"SMS Service Enabled: {sms_service.is_enabled()}")
        
        if sms_service.is_enabled():
            print("✅ Twilio client is properly configured")
        else:
            print("⚠️  SMS service is not configured - using simulated sending")
            print("   To enable Twilio, set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_PHONE_NUMBER in your .env file")
        
        # Test sending SMS (simulated)
        print("\nTesting SMS sending...")
        result = sms_service.send_sms(
            to_phone="+8619864682402",
            message="Test message from Yona Marketing"
        )
        
        print(f"SMS Send Result: {result['status']}")
        print(f"Message: {result['message']}")
        if 'message_id' in result:
            print(f"Message ID: {result['message_id']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing SMS service: {e}")
        return False

def test_messaging_service():
    """Test the messaging service SMS functionality"""
    print("\nTesting Messaging Service SMS Integration")
    print("=" * 40)
    
    try:
        from app.services.messaging_service import messaging_service
        
        # Test sending SMS through messaging service
        print("Testing SMS sending through messaging service...")
        result = messaging_service.send_sms({
            "tenant_id": 1,
            "lead_id": 1,
            "to_phone": "+8619864682402",
            "content": "Test SMS from Yona Marketing messaging service"
        })
        
        print(f"Messaging Service SMS Result: {result['status']}")
        print(f"Message: {result['provider_response']}")
        if 'message_id' in result:
            print(f"Message ID: {result['message_id']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing messaging service SMS: {e}")
        return False

if __name__ == "__main__":
    print("Yona Marketing - SMS Service Test")
    print("=" * 35)
    
    success = True
    success &= test_sms_service()
    success &= test_messaging_service()
    
    if success:
        print("\n✅ All SMS service tests completed successfully")
        sys.exit(0)
    else:
        print("\n❌ Some tests failed")
        sys.exit(1)