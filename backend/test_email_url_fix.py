"""
Test script to verify email URL fix for unsubscribe, preferences, and help links.

This test uses the development database to verify that:
1. The base variable builder correctly uses FRONTEND_URL for app pages
2. The store_domain is only used for cart/checkout URLs
3. The generated URLs are correct for checkout abandonment campaigns
"""

import asyncio
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from app.services.message_builders.base import VariableBuilder, MessageBuilderContext
from app.services.message_builders import VariableBuilderFactory
from app.core.config import settings
from app.services.database_service import db_service


class TestVariableBuilder(VariableBuilder):
    """Test variable builder that exposes _build_base_variables"""
    
    async def build(self, builder_context: MessageBuilderContext) -> dict:
        return self._build_base_variables(builder_context.context)


async def test_base_variables_url_generation():
    """Test that base variables generate correct URLs"""
    print("=" * 60)
    print("TEST 1: Base Variables URL Generation")
    print("=" * 60)
    
    # Create test context
    test_context = {
        "customer": {
            "id": "0c0aaf31-57ac-4e71-bca8-05820a31ec1c",
            "first_name": "Steven",
            "email": "steven@example.com"
        },
        "store": {
            "id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
            "domain": "yona-prod.myshopify.com",
            "name": "Yona Prod Store",
            "merchant_email": "merchant@example.com"
        },
        "product": {
            "title": "Test Product",
            "price": "99.99"
        }
    }
    
    # Build base variables
    builder = TestVariableBuilder()
    variables = builder._build_base_variables(test_context)
    
    print(f"\nFRONTEND_URL from settings: {settings.FRONTEND_URL}")
    print(f"Store domain: {test_context['store']['domain']}")
    print(f"Customer ID: {test_context['customer']['id']}")
    
    print("\n--- Generated URLs ---")
    print(f"unsubscribe_url: {variables['unsubscribe_url']}")
    print(f"preferences_url: {variables['preferences_url']}")
    print(f"help_url: {variables['help_url']}")
    print(f"cart_url: {variables['cart_url']}")
    
    # Validate URLs
    frontend_url = settings.FRONTEND_URL.rstrip("/") if settings.FRONTEND_URL else ""
    store_domain = test_context['store']['domain']
    customer_id = test_context['customer']['id']
    
    errors = []
    
    # Check unsubscribe URL uses FRONTEND_URL
    expected_unsubscribe = f"{frontend_url}/unsubscribe?customer={customer_id}"
    if variables['unsubscribe_url'] != expected_unsubscribe:
        errors.append(f"❌ unsubscribe_url mismatch!")
        errors.append(f"   Expected: {expected_unsubscribe}")
        errors.append(f"   Got:      {variables['unsubscribe_url']}")
    else:
        print(f"\n✅ unsubscribe_url correctly uses FRONTEND_URL")
    
    # Check preferences URL uses FRONTEND_URL
    expected_preferences = f"{frontend_url}/settings/email?customer={customer_id}"
    if variables['preferences_url'] != expected_preferences:
        errors.append(f"❌ preferences_url mismatch!")
        errors.append(f"   Expected: {expected_preferences}")
        errors.append(f"   Got:      {variables['preferences_url']}")
    else:
        print(f"✅ preferences_url correctly uses FRONTEND_URL")
    
    # Check help URL uses FRONTEND_URL
    expected_help = f"{frontend_url}/help"
    if variables['help_url'] != expected_help:
        errors.append(f"❌ help_url mismatch!")
        errors.append(f"   Expected: {expected_help}")
        errors.append(f"   Got:      {variables['help_url']}")
    else:
        print(f"✅ help_url correctly uses FRONTEND_URL")
    
    # Check cart URL uses store_domain
    expected_cart = f"https://{store_domain}/cart"
    if variables['cart_url'] != expected_cart:
        errors.append(f"❌ cart_url mismatch!")
        errors.append(f"   Expected: {expected_cart}")
        errors.append(f"   Got:      {variables['cart_url']}")
    else:
        print(f"✅ cart_url correctly uses store_domain")
    
    # Check that unsubscribe/preferences/help do NOT contain myshopify.com
    if "myshopify.com" in variables['unsubscribe_url']:
        errors.append(f"❌ unsubscribe_url incorrectly contains myshopify.com!")
    if "myshopify.com" in variables['preferences_url']:
        errors.append(f"❌ preferences_url incorrectly contains myshopify.com!")
    if "myshopify.com" in variables['help_url']:
        errors.append(f"❌ help_url incorrectly contains myshopify.com!")
    
    if not errors:
        print("\n✅ All URL tests passed!")
        return True
    else:
        print("\n" + "\n".join(errors))
        return False


async def test_checkout_abandonment_builder():
    """Test checkout abandonment variable builder with real database"""
    print("\n" + "=" * 60)
    print("TEST 2: Checkout Abandonment Variable Builder (with DB)")
    print("=" * 60)
    
    try:
        # Get a real store from the database
        from sqlalchemy import text
        from app.db import engine
        
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, domain, name
                FROM stores 
                WHERE domain IS NOT NULL 
                LIMIT 1
            """))
            store_row = result.fetchone()
            
            if not store_row:
                print("⚠️  No stores found in database, skipping DB test")
                return True
            
            store_id, store_domain, store_name = store_row
            merchant_email = None
            print(f"\nUsing real store from DB:")
            print(f"  Store ID: {store_id}")
            print(f"  Domain: {store_domain}")
            print(f"  Name: {store_name}")
        
        # Get a real customer from the database
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT id, first_name, email 
                FROM customers 
                WHERE store_id = :store_id 
                LIMIT 1
            """), {"store_id": str(store_id)})
            customer_row = result.fetchone()
            
            if not customer_row:
                print("⚠️  No customers found for this store, using test customer")
                customer_id = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"
                first_name = "Test"
                email = "test@example.com"
            else:
                customer_id, first_name, email = customer_row
                print(f"\nUsing real customer from DB:")
                print(f"  Customer ID: {customer_id}")
                print(f"  First Name: {first_name}")
                print(f"  Email: {email}")
        
        # Build context with real data
        context = {
            "customer": {
                "id": str(customer_id),
                "first_name": first_name or "Test",
                "email": email or "test@example.com"
            },
            "store": {
                "id": str(store_id),
                "domain": store_domain,
                "name": store_name or "Test Store",
                "merchant_email": merchant_email or "support@yonamark.com"
            },
            "event": {
                "checkout_token": "test_token_123"
            }
        }
        
        # Get the checkout abandonment builder
        builder = VariableBuilderFactory.get_builder("checkout_abandonment")
        
        # Create builder context
        builder_context = MessageBuilderContext(
            context=context,
            service=None,
            campaign_type="checkout_abandonment"
        )
        
        # Build variables
        variables = await builder.build(builder_context)
        
        print(f"\n--- Generated URLs for Checkout Abandonment ---")
        print(f"unsubscribe_url: {variables.get('unsubscribe_url', 'NOT SET')}")
        print(f"preferences_url: {variables.get('preferences_url', 'NOT SET')}")
        print(f"help_url: {variables.get('help_url', 'NOT SET')}")
        print(f"checkout_url: {variables.get('checkout_url', 'NOT SET')}")
        
        # Validate URLs
        frontend_url = settings.FRONTEND_URL.rstrip("/") if settings.FRONTEND_URL else ""
        errors = []
        
        # Check that app URLs use FRONTEND_URL
        if frontend_url:
            if not variables.get('unsubscribe_url', '').startswith(frontend_url):
                errors.append(f"❌ unsubscribe_url doesn't start with FRONTEND_URL")
            else:
                print(f"\n✅ unsubscribe_url uses FRONTEND_URL")
                
            if not variables.get('preferences_url', '').startswith(frontend_url):
                errors.append(f"❌ preferences_url doesn't start with FRONTEND_URL")
            else:
                print(f"✅ preferences_url uses FRONTEND_URL")
                
            if not variables.get('help_url', '').startswith(frontend_url):
                errors.append(f"❌ help_url doesn't start with FRONTEND_URL")
            else:
                print(f"✅ help_url uses FRONTEND_URL")
        
        # Check that checkout URL uses store domain
        checkout_url = variables.get('checkout_url', '')
        if store_domain and checkout_url:
            if store_domain not in checkout_url:
                errors.append(f"❌ checkout_url doesn't contain store_domain")
            else:
                print(f"✅ checkout_url uses store_domain")
        
        # Check that app URLs do NOT contain myshopify.com
        if "myshopify.com" in variables.get('unsubscribe_url', ''):
            errors.append(f"❌ unsubscribe_url incorrectly contains myshopify.com!")
        if "myshopify.com" in variables.get('preferences_url', ''):
            errors.append(f"❌ preferences_url incorrectly contains myshopify.com!")
        if "myshopify.com" in variables.get('help_url', ''):
            errors.append(f"❌ help_url incorrectly contains myshopify.com!")
        
        if not errors:
            print("\n✅ Checkout abandonment URL tests passed!")
            return True
        else:
            print("\n" + "\n".join(errors))
            return False
            
    except Exception as e:
        print(f"❌ Error during DB test: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("EMAIL URL FIX VERIFICATION TESTS")
    print("=" * 60)
    print(f"\nUsing FRONTEND_URL: {settings.FRONTEND_URL}")
    
    results = []
    
    # Test 1: Base variables
    results.append(await test_base_variables_url_generation())
    
    # Test 2: Checkout abandonment with real DB
    results.append(await test_checkout_abandonment_builder())
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    passed = sum(results)
    total = len(results)
    
    if all(results):
        print(f"\n✅ All {total} tests passed!")
        print("\nThe email URL fix is working correctly:")
        print("  - Unsubscribe URLs use FRONTEND_URL")
        print("  - Preferences URLs use FRONTEND_URL")
        print("  - Help URLs use FRONTEND_URL")
        print("  - Cart/Checkout URLs use store_domain")
        return 0
    else:
        print(f"\n❌ {total - passed}/{total} tests failed!")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
