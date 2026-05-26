#!/usr/bin/env python3
"""
Test script for the email service implementation
"""

import sys
import os

# Add the backend directory to the path so we can import our modules
sys.path.append(os.path.join(os.path.dirname(__file__)))

from app.services.email_service import email_service
from app.core.config import settings

def test_email_service():
    """Test the email service functionality"""
    print("Testing Email Service")
    print("=" * 30)
    
    # Check if email service is enabled
    print(f"Email service enabled: {email_service.is_enabled()}")
    
    # Check if SendGrid API key is configured
    sendgrid_key = getattr(settings, 'SENDGRID_API_KEY', None)
    print(f"SendGrid API key configured: {bool(sendgrid_key)}")
    
    # Test sending an email (will be simulated if SendGrid is not configured)
    print("\nSending test email...")
    result = email_service.send_email(
        from_email=settings.DEFAULT_FROM_EMAIL,
        to_emails="271162565@qq.com",
        subject="Test Email from Yona Marketing",
        content="<h1>Test Email</h1><p>This is a test email from the Yona Marketing platform.</p>"
    )
    
    print(f"Email send result: {result}")
    
    if result["status"] == "success":
        print("✅ Email service is working correctly")
    else:
        print("❌ Email service encountered an error")
        print(f"Error: {result.get('error_details', 'Unknown error')}")

if __name__ == "__main__":
    test_email_service()