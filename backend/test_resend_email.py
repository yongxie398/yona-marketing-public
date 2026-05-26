#!/usr/bin/env python3
"""
Test script for Resend email service
Usage: python test_resend_email.py
"""

import asyncio
import os
import sys

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Clear proxy environment variables before importing email_service
os.environ.pop("https_proxy", None)
os.environ.pop("http_proxy", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("HTTP_PROXY", None)
os.environ["NO_PROXY"] = "api.resend.com,api.sendgrid.com"

from app.services.email_service import email_service


async def test_resend_email():
    """Test sending email via Resend"""
    print("=" * 60)
    print("Resend Email Service Test")
    print("=" * 60)
    
    # Check if Resend is available
    print(f"\n1. Email Provider: {email_service.email_provider}")
    print(f"2. Service Enabled: {email_service.enabled}")
    
    if not email_service.enabled:
        print("\n❌ Email service is not enabled!")
        print("   Please check your .env file and ensure RESEND_API_KEY is set")
        print("   and EMAIL_PROVIDER is set to 'resend'")
        return
    
    # Test email parameters
    test_email = input("\nEnter recipient email address: ").strip()
    if not test_email:
        print("❌ No email address provided. Exiting.")
        return
    
    from_email = input("Enter sender email (default: onboarding@resend.dev): ").strip()
    if not from_email:
        from_email = "onboarding@resend.dev"
    
    print(f"\n3. Sending test email...")
    print(f"   From: {from_email}")
    print(f"   To: {test_email}")
    
    try:
        result = await email_service.send_email(
            from_email=from_email,
            to_emails=test_email,
            subject="Test Email from Resend",
            content="""
            <html>
                <body style="font-family: Arial, sans-serif; padding: 20px;">
                    <h2>Hello!</h2>
                    <p>This is a test email sent via Resend.</p>
                    <p>If you received this, the email service is working correctly!</p>
                    <hr>
                    <p style="color: #666; font-size: 12px;">
                        Sent from Yona Marketing Platform
                    </p>
                </body>
            </html>
            """,
            reply_to=None
        )
        
        print(f"\n4. Result:")
        print(f"   Status: {result['status']}")
        print(f"   Message: {result['message']}")
        print(f"   Message ID: {result.get('message_id', 'N/A')}")
        print(f"   Provider: {result.get('provider', 'N/A')}")
        
        if result['status'] == 'success':
            print("\n✅ Email sent successfully!")
        else:
            print("\n❌ Failed to send email!")
            if 'error_details' in result:
                print(f"   Error Details: {result['error_details']}")
                
    except Exception as e:
        print(f"\n❌ Exception occurred: {type(e).__name__}")
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()


async def test_resend_direct():
    """Test Resend API directly without email_service"""
    print("\n" + "=" * 60)
    print("Direct Resend API Test")
    print("=" * 60)
    
    try:
        import resend
        
        # Get API key from environment
        from app.core.config import settings
        api_key = settings.RESEND_API_KEY
        
        if not api_key:
            print("\n❌ RESEND_API_KEY not found in settings!")
            return
        
        resend.api_key = api_key
        
        print(f"\n1. Resend API Key: {'*' * (len(api_key) - 4)}{api_key[-4:]}")
        
        test_email = input("\nEnter recipient email address: ").strip()
        if not test_email:
            print("❌ No email address provided. Exiting.")
            return
        
        from_email = input("Enter sender email (default: onboarding@resend.dev): ").strip()
        if not from_email:
            from_email = "onboarding@resend.dev"
        
        print(f"\n2. Sending email directly via Resend API...")
        
        params = {
            "from": from_email,
            "to": [test_email],
            "subject": "Direct Resend API Test",
            "html": """
            <html>
                <body style="font-family: Arial, sans-serif; padding: 20px;">
                    <h2>Direct API Test</h2>
                    <p>This email was sent directly using the Resend Python SDK.</p>
                    <p>Timestamp: {}</p>
                </body>
            </html>
            """.format(asyncio.get_event_loop().time())
        }
        
        response = resend.Emails.send(params)
        
        print(f"\n3. Response:")
        print(f"   {response}")
        print("\n✅ Direct API test completed!")
        
    except ImportError:
        print("\n❌ Resend library not installed!")
        print("   Run: pip install resend")
    except Exception as e:
        print(f"\n❌ Exception occurred: {type(e).__name__}")
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """Main menu"""
    print("\n" + "=" * 60)
    print("Resend Email Testing Tool")
    print("=" * 60)
    print("\nOptions:")
    print("1. Test via EmailService (recommended)")
    print("2. Test Resend API directly")
    print("3. Run both tests")
    print("q. Quit")
    
    choice = input("\nSelect option (1/2/3/q): ").strip().lower()
    
    if choice == '1':
        await test_resend_email()
    elif choice == '2':
        await test_resend_direct()
    elif choice == '3':
        await test_resend_email()
        await test_resend_direct()
    elif choice == 'q':
        print("\nExiting...")
    else:
        print("\nInvalid option!")


if __name__ == "__main__":
    asyncio.run(main())
