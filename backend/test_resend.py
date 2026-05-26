"""
Test script for Resend email integration
"""
import os
import sys

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Set environment variables for testing
os.environ["EMAIL_PROVIDER"] = "resend"
os.environ["RESEND_API_KEY"] = os.getenv("RESEND_API_KEY", "your-resend-api-key")
os.environ["DEFAULT_FROM_EMAIL"] = os.getenv("DEFAULT_FROM_EMAIL", "onboarding@resend.dev")

from app.services.email_service import EmailService

def test_resend_email():
    """Test sending an email via Resend"""
    print("\n🧪 Testing Resend Email Integration\n")
    
    # Create email service
    email_service = EmailService()
    
    # Check if enabled
    print(f"Email service enabled: {email_service.is_enabled()}")
    print(f"Email provider: {email_service.email_provider}")
    
    if not email_service.is_enabled():
        print("\n⚠️  Email service is not enabled. Check your RESEND_API_KEY environment variable.")
        return
    
    # Test sending an email
    from_email = os.getenv("DEFAULT_FROM_EMAIL", "onboarding@resend.dev")
    to_email = "test@example.com"  # Replace with your email for testing
    subject = "Test Email from Yona Marketing"
    content = """
    <html>
        <body>
            <h1>Hello from Yona Marketing!</h1>
            <p>This is a test email sent via Resend.</p>
            <p>If you received this, the Resend integration is working correctly!</p>
        </body>
    </html>
    """
    
    print(f"\n📧 Sending test email:")
    print(f"   From: {from_email}")
    print(f"   To: {to_email}")
    print(f"   Subject: {subject}")
    
    result = email_service.send_email(
        from_email=from_email,
        to_emails=to_email,
        subject=subject,
        content=content
    )
    
    print(f"\n📨 Result:")
    print(f"   Status: {result['status']}")
    print(f"   Message: {result['message']}")
    print(f"   Provider: {result.get('provider', 'unknown')}")
    if 'message_id' in result:
        print(f"   Message ID: {result['message_id']}")
    if 'error_details' in result:
        print(f"   Error Details: {result['error_details']}")

if __name__ == "__main__":
    test_resend_email()
