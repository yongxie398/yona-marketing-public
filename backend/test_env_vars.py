#!/usr/bin/env python3
"""
Test script to verify environment variables are loaded correctly
"""

import os
from app.core.config import settings

def test_environment_variables():
    """Test that AWS environment variables are properly loaded"""
    print("=" * 60)
    print("Environment Variables Test")
    print("=" * 60)
    
    print(f"EMAIL_PROVIDER: {settings.EMAIL_PROVIDER}")
    print(f"AWS_REGION: {settings.AWS_REGION}")
    print(f"AWS_ACCESS_KEY_ID: {'SET' if settings.AWS_ACCESS_KEY_ID else 'NOT SET'}")
    print(f"AWS_SECRET_ACCESS_KEY: {'SET' if settings.AWS_SECRET_ACCESS_KEY else 'NOT SET'}")
    print(f"LAMBDA_EMAIL_ENDPOINT: {settings.LAMBDA_EMAIL_ENDPOINT or 'NOT SET'}")
    print(f"SENDGRID_API_KEY: {'SET' if settings.SENDGRID_API_KEY else 'NOT SET'}")
    
    # Test the actual environment variables
    print("\nActual Environment Variables:")
    print(f"AWS_ACCESS_KEY_ID: {os.getenv('AWS_ACCESS_KEY_ID', 'NOT SET')}")
    print(f"AWS_SECRET_ACCESS_KEY: {os.getenv('AWS_SECRET_ACCESS_KEY', 'NOT SET')}")
    print(f"AWS_REGION: {os.getenv('AWS_REGION', 'NOT SET')}")
    print(f"EMAIL_PROVIDER: {os.getenv('EMAIL_PROVIDER', 'NOT SET')}")
    
    # Check if we can initialize the email service
    try:
        from app.services.email_service import email_service
        print(f"\nEmail Service Provider: {email_service.email_provider}")
        print(f"Email Service Enabled: {email_service.enabled}")
        
        if email_service.ses_client:
            print("✅ SES client initialized")
        else:
            print("❌ SES client not initialized")
            
    except Exception as e:
        print(f"❌ Error initializing email service: {e}")
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)

if __name__ == "__main__":
    test_environment_variables()