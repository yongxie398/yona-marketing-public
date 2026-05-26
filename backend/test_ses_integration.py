#!/usr/bin/env python3
"""
Test script to verify Amazon SES integration with the updated email service
"""

import asyncio
import os
from app.services.email_service import email_service

def test_ses_configuration():
    """Test that SES configuration is properly set up"""
    print("Testing SES Configuration...")
    print(f"Email provider configured: {email_service.email_provider}")
    print(f"Email service enabled: {email_service.enabled}")
    print(f"SES available: {email_service.__class__.__dict__.get('SES_AVAILABLE', 'Unknown')}")
    print(f"SendGrid available: {email_service.__class__.__dict__.get('SENDGRID_AVAILABLE', 'Unknown')}")
    
    # Show current provider status
    if email_service.email_provider == "ses":
        print("✅ Using Amazon SES as the email provider")
        if email_service.ses_client:
            print("✅ SES client is initialized")
        else:
            print("❌ SES client is not initialized - check AWS credentials")
    else:
        print(f"⚠️  Using {email_service.email_provider} as the email provider")
    
    return email_service.enabled

def test_email_sending():
    """Test sending an email via the configured provider"""
    print("\nTesting email sending functionality...")
    
    # Test email parameters
    from_email = "sender@example.com"  # Replace with verified sender
    to_email = "recipient@example.com"  # Replace with test recipient
    subject = "Test Email from Amazon SES Integration"
    content = """
    <html>
        <body>
            <h2>Amazon SES Integration Test</h2>
            <p>This email is sent using the Amazon SES integration.</p>
            <p>If you're seeing this, the integration is working!</p>
        </body>
    </html>
    """
    
    print(f"Attempting to send email from {from_email} to {to_email}")
    print(f"Subject: {subject}")
    
    result = email_service.send_email(
        from_email=from_email,
        to_emails=to_email,
        subject=subject,
        content=content
    )
    
    print(f"Email sending result: {result}")
    return result

def test_with_mock_data():
    """Test the email service with mock data to simulate real usage"""
    print("\nTesting with mock data...")
    
    # This simulates how the email service would be used in the application
    mock_email_data = {
        "from_email": "test@yona.marketing",
        "to_emails": "customer@example.com",
        "subject": "Welcome to Our Platform!",
        "content": "<h1>Welcome!</h1><p>Thanks for joining us.</p>",
        "cc_emails": None,
        "bcc_emails": None
    }
    
    result = email_service.send_email(**mock_email_data)
    print(f"Mock email result: {result}")
    
    return result

async def main():
    print("=" * 60)
    print("Amazon SES Integration Test")
    print("=" * 60)
    
    # Test configuration
    is_configured = test_ses_configuration()
    
    if not is_configured:
        print("\n⚠️  Warning: Email service is not properly configured.")
        print("   Please set the following environment variables:")
        print("   - EMAIL_PROVIDER=ses")
        print("   - AWS_ACCESS_KEY_ID=your_aws_access_key")
        print("   - AWS_SECRET_ACCESS_KEY=your_aws_secret_key")
        print("   - AWS_REGION=your_aws_region (e.g., us-east-1)")
        print("\n   Or install boto3: pip install boto3")
    else:
        print("\n✅ Email service is properly configured!")
    
    # Test with mock data regardless of actual configuration
    test_with_mock_data()
    
    print("\n" + "=" * 60)
    print("Test completed!")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())