"""
Test script to verify Partner API configuration and test app credit creation.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from app.core.config import settings
from app.services.shopify_billing_service import ShopifyBillingService
from app.db import engine
from sqlalchemy.orm import Session
from app.models.store_sqlalchemy import Store

async def test_partner_api_config():
    """Test Partner API configuration."""
    print("=" * 60)
    print("Testing Partner API Configuration")
    print("=" * 60)
    
    # Check configuration
    print(f"\n1. Configuration Check:")
    print(f"   SHOPIFY_PARTNER_API_TOKEN: {'✓ Configured' if settings.SHOPIFY_PARTNER_API_TOKEN else '✗ Missing'}")
    print(f"   SHOPIFY_PARTNER_ORG_ID: {settings.SHOPIFY_PARTNER_ORG_ID or '✗ Missing'}")
    print(f"   SHOPIFY_PARTNER_APP_ID: {settings.SHOPIFY_PARTNER_APP_ID or '✗ Missing'}")
    print(f"   SHOPIFY_PARTNER_API_VERSION: {settings.SHOPIFY_PARTNER_API_VERSION}")
    
    # Validate configuration
    is_valid, error = ShopifyBillingService._validate_partner_api_config()
    print(f"\n2. Configuration Validation:")
    if is_valid:
        print("   ✓ Configuration is valid")
    else:
        print(f"   ✗ Configuration error: {error}")
        return False
    
    return True

async def test_get_partners_shop_id():
    """Test getting Partners shop ID for a store."""
    print("\n" + "=" * 60)
    print("Testing Partners Shop ID Resolution")
    print("=" * 60)
    
    # Get store from database
    with Session(engine) as session:
        store = session.query(Store).filter(
            Store.domain == "yona-prod.myshopify.com"
        ).first()
        
        if not store:
            print("✗ Store not found in database")
            return False
        
        print(f"\n1. Store Information:")
        print(f"   Store ID: {store.id}")
        print(f"   Domain: {store.domain}")
        print(f"   Platform Store ID: {store.platform_store_id}")
        
        # Test shop ID resolution
        print(f"\n2. Testing Shop ID Resolution:")
        try:
            shop_id = await ShopifyBillingService._get_partners_shop_id(store)
            if shop_id:
                print(f"   ✓ Resolved Shop ID: {shop_id}")
                return True
            else:
                print(f"   ✗ Could not resolve shop ID")
                return False
        except Exception as e:
            print(f"   ✗ Error: {e}")
            return False

async def test_create_app_credit():
    """Test creating an app credit (small test amount)."""
    print("\n" + "=" * 60)
    print("Testing App Credit Creation")
    print("=" * 60)
    
    # Get store from database
    with Session(engine) as session:
        store = session.query(Store).filter(
            Store.domain == "yona-prod.myshopify.com"
        ).first()
        
        if not store:
            print("✗ Store not found in database")
            return False
        
        print(f"\n1. Store: {store.domain}")
        print(f"   Store ID: {store.id}")
        
        # Try to create a test credit (small amount)
        print(f"\n2. Creating test app credit ($0.01)...")
        try:
            result = await ShopifyBillingService.create_app_credit(
                store_id=store.id,
                amount=0.01,
                description="Test credit - Partner API validation",
                test=True
            )
            
            print(f"\n3. Result:")
            print(f"   Success: {result.get('success')}")
            print(f"   Credit ID: {result.get('credit_id')}")
            print(f"   API Method: {result.get('api_method')}")
            
            if result.get('success'):
                print("\n   ✓ App credit created successfully!")
                return True
            else:
                print(f"\n   ✗ Failed: {result.get('error')}")
                print(f"   Requires manual action: {result.get('requires_manual_action')}")
                return False
                
        except Exception as e:
            print(f"\n   ✗ Exception: {e}")
            import traceback
            traceback.print_exc()
            return False

async def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("Partner API Fix Verification")
    print("=" * 60)
    
    # Test 1: Configuration
    config_ok = await test_partner_api_config()
    if not config_ok:
        print("\n✗ Configuration test failed. Please check your .env file.")
        return
    
    # Test 2: Shop ID resolution
    shop_id_ok = await test_get_partners_shop_id()
    if not shop_id_ok:
        print("\n✗ Shop ID resolution failed.")
        return
    
    # Test 3: Create app credit
    credit_ok = await test_create_app_credit()
    if credit_ok:
        print("\n" + "=" * 60)
        print("✓ All tests passed! Partner API is working correctly.")
        print("=" * 60)
    else:
        print("\n" + "=" * 60)
        print("✗ App credit creation failed. Check the error logs above.")
        print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
