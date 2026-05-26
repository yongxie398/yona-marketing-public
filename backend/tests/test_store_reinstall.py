#!/usr/bin/env python3
"""Test script for store reinstallation with metadata update"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from uuid import UUID
from datetime import datetime

# Test configuration
TEST_STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"  # yona-prod store

# Simulated store data from frontend (what Shopify API returns)
TEST_STORE_DATA = {
    "domain": "yona-prod.myshopify.com",
    "name": "yona-prod",
    "platform": "shopify",
    "platform_store_id": "99472933152",
    "currency": "USD",
    "brand_tone": "minimal",
    "status": "active",
    "frequency_caps": {"daily": 50, "weekly": 1000},
    "paused": False,
    "access_token": "shpat_test_token",
    "hmac_secret": "shpss_test_secret",
    "config_updated_at": datetime.utcnow().isoformat(),
    # Metadata from Shopify API
    "email": "yongxie398@gmail.com",
    "customer_email": "yongxie398@gmail.com",
    "timezone": "America/New_York",
    "myshopify_domain": "yona-prod.myshopify.com",
    "shop_owner": "yong xie",
    "money_format": "${{amount}}",
    "plan_display_name": "basic"
}


class MockStoreCreate:
    """Mock StoreCreate object"""
    def __init__(self, data):
        self.domain = data["domain"]
        self.name = data["name"]
        self.platform = data["platform"]
        self.platform_store_id = data["platform_store_id"]
        self.currency = data["currency"]
        self.brand_tone = data["brand_tone"]
        self.status = data["status"]
        self.frequency_caps = data["frequency_caps"]
        self.paused = data["paused"]
        self.access_token = data["access_token"]
        self.hmac_secret = data["hmac_secret"]
        self.config_updated_at = data["config_updated_at"]
        self.email = data["email"]
        self.customer_email = data["customer_email"]
        self.timezone = data["timezone"]
        self.myshopify_domain = data["myshopify_domain"]
        self.shop_owner = data["shop_owner"]
        self.money_format = data["money_format"]
        self.plan_display_name = data["plan_display_name"]


async def test_new_methods_exist():
    """Test that new methods exist in StoreService"""
    print("\n=== Test: New Methods Exist ===")
    
    from app.services.multitenancy_service import StoreService
    
    # Check methods exist
    assert hasattr(StoreService, 'update_store_with_metadata'), "Missing update_store_with_metadata method"
    assert hasattr(StoreService, 'reactivate_store_full'), "Missing reactivate_store_full method"
    
    print("✅ New methods exist in StoreService")
    return True


async def test_update_store_with_metadata():
    """Test updating store with metadata"""
    print("\n=== Test: Update Store With Metadata ===")
    
    from app.services.multitenancy_service import StoreService
    from app.services.database_service import DatabaseService
    
    try:
        # Get current store state
        store = await DatabaseService.get_store(UUID(TEST_STORE_ID))
        if not store:
            print(f"❌ Store {TEST_STORE_ID} not found")
            return False
        
        print(f"Before update:")
        print(f"  email: {store.email}")
        print(f"  timezone: {store.timezone}")
        print(f"  myshopify_domain: {store.myshopify_domain}")
        
        # Create mock store data
        mock_data = MockStoreCreate(TEST_STORE_DATA)
        
        # Update store
        updated_store = await StoreService.update_store_with_metadata(
            UUID(TEST_STORE_ID), 
            mock_data
        )
        
        print(f"After update:")
        print(f"  email: {updated_store.email}")
        print(f"  timezone: {updated_store.timezone}")
        print(f"  myshopify_domain: {updated_store.myshopify_domain}")
        
        # Verify fields were updated
        assert updated_store.email == "yongxie398@gmail.com", f"Email not updated: {updated_store.email}"
        assert updated_store.timezone == "America/New_York", f"Timezone not updated: {updated_store.timezone}"
        assert updated_store.myshopify_domain == "yona-prod.myshopify.com", f"Domain not updated: {updated_store.myshopify_domain}"
        
        print("✅ Store metadata updated successfully")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_coalesce_behavior():
    """Test that COALESCE preserves existing data"""
    print("\n=== Test: COALESCE Preserves Existing Data ===")
    
    from app.services.multitenancy_service import StoreService
    from app.services.database_service import DatabaseService
    
    try:
        # First, set a value for email
        store = await DatabaseService.get_store(UUID(TEST_STORE_ID))
        if not store:
            print(f"❌ Store {TEST_STORE_ID} not found")
            return False
        
        # Create mock data with null email (simulating missing data)
        test_data = MockStoreCreate(TEST_STORE_DATA)
        test_data.email = None  # Simulate missing email
        
        # Update store
        updated_store = await StoreService.update_store_with_metadata(
            UUID(TEST_STORE_ID), 
            test_data
        )
        
        # Email should still be the previously set value (COALESCE preserves it)
        print(f"Email after null update: {updated_store.email}")
        
        # The email should still be there from previous test
        assert updated_store.email is not None, "Email was overwritten with null"
        
        print("✅ COALESCE correctly preserves existing data")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_backend_endpoint():
    """Test the backend register endpoint"""
    print("\n=== Test: Backend Register Endpoint ===")
    
    # This would require the backend to be running
    # For now, just verify the endpoint code exists
    
    router_path = os.path.join(
        os.path.dirname(__file__), '..', 
        'app', 'api', 'api_v1', 'dynamic_router.py'
    )
    
    with open(router_path, 'r') as f:
        content = f.read()
    
    # Check that new methods are called
    assert 'update_store_with_metadata' in content, "Endpoint not using update_store_with_metadata"
    assert 'reactivate_store_full' in content, "Endpoint not using reactivate_store_full"
    
    print("✅ Backend endpoint updated to use new methods")
    return True


async def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("Store Reinstallation - Metadata Update Tests")
    print("=" * 60)
    print(f"Test Store ID: {TEST_STORE_ID}")
    
    tests = [
        ("New Methods Exist", test_new_methods_exist),
        ("Update Store With Metadata", test_update_store_with_metadata),
        ("COALESCE Behavior", test_coalesce_behavior),
        ("Backend Endpoint", test_backend_endpoint),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            result = await test_func()
            results.append((name, result))
        except Exception as e:
            print(f"❌ {name} test crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed!")
        print("\nNext step: Reinstall the app and verify metadata is populated")
        return 0
    else:
        print("\n⚠️ Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
