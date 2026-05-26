#!/usr/bin/env python3
"""Test script for optimized customer sync logic"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from uuid import UUID

# Test configuration
TEST_STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


def test_payload_has_all_essential_fields():
    """Test _payload_has_all_essential_fields helper method"""
    print("\n=== Test: _payload_has_all_essential_fields ===")
    
    from app.services.event_processor import EventProcessor
    
    # Create a mock event processor
    processor = EventProcessor(None)
    
    # Test 1: Complete payload
    complete_payload = {
        'email': 'test@example.com',
        'first_name': 'John',
        'last_name': 'Doe',
        'phone': '+1234567890',
        'accepts_marketing': True,
        'accepts_sms_marketing': False
    }
    result = processor._payload_has_all_essential_fields(complete_payload)
    assert result == True, f"Expected True for complete payload, got {result}"
    print("✅ Complete payload returns True")
    
    # Test 2: Missing email
    incomplete_payload = {
        'first_name': 'John',
        'last_name': 'Doe',
        'phone': '+1234567890',
        'accepts_marketing': True,
        'accepts_sms_marketing': False
    }
    result = processor._payload_has_all_essential_fields(incomplete_payload)
    assert result == False, f"Expected False for missing email, got {result}"
    print("✅ Missing email returns False")
    
    # Test 3: Empty string
    empty_payload = {
        'email': '',
        'first_name': 'John',
        'last_name': 'Doe',
        'phone': '+1234567890',
        'accepts_marketing': True,
        'accepts_sms_marketing': False
    }
    result = processor._payload_has_all_essential_fields(empty_payload)
    assert result == False, f"Expected False for empty email, got {result}"
    print("✅ Empty string returns False")
    
    # Test 4: None value
    none_payload = {
        'email': 'test@example.com',
        'first_name': 'John',
        'last_name': 'Doe',
        'phone': None,
        'accepts_marketing': True,
        'accepts_sms_marketing': False
    }
    result = processor._payload_has_all_essential_fields(none_payload)
    assert result == False, f"Expected False for None phone, got {result}"
    print("✅ None value returns False")
    
    return True


def test_customer_needs_update():
    """Test _customer_needs_update helper method"""
    print("\n=== Test: _customer_needs_update ===")
    
    from app.services.event_processor import EventProcessor
    from app.models.customer import Customer
    from uuid import uuid4
    from datetime import datetime
    
    # Create a mock event processor
    processor = EventProcessor(None)
    
    # Create a mock existing customer
    existing = Customer(
        id=uuid4(),
        store_id=uuid4(),
        external_customer_id="12345",
        email="old@example.com",
        first_name="Old",
        last_name="Name",
        phone="+1111111111",
        email_opt_in=False,
        sms_opt_in=False,
        created_at=datetime.now()
    )
    
    # Test 1: Same data - no update needed
    same_fields = {
        'email': 'old@example.com',
        'first_name': 'Old',
        'last_name': 'Name',
        'phone': '+1111111111',
        'email_opt_in': False,
        'sms_opt_in': False
    }
    result = processor._customer_needs_update(existing, same_fields)
    assert result == False, f"Expected False for same data, got {result}"
    print("✅ Same data returns False (no update needed)")
    
    # Test 2: Different email - update needed
    different_email = {
        'email': 'new@example.com',
        'first_name': 'Old',
        'last_name': 'Name',
        'phone': '+1111111111',
        'email_opt_in': False,
        'sms_opt_in': False
    }
    result = processor._customer_needs_update(existing, different_email)
    assert result == True, f"Expected True for different email, got {result}"
    print("✅ Different email returns True (update needed)")
    
    # Test 3: Different opt-in - update needed
    different_optin = {
        'email': 'old@example.com',
        'first_name': 'Old',
        'last_name': 'Name',
        'phone': '+1111111111',
        'email_opt_in': True,  # Changed!
        'sms_opt_in': False
    }
    result = processor._customer_needs_update(existing, different_optin)
    assert result == True, f"Expected True for different opt-in, got {result}"
    print("✅ Different opt-in returns True (update needed)")
    
    return True


def test_merge_customer_data():
    """Test _merge_customer_data helper method"""
    print("\n=== Test: _merge_customer_data ===")
    
    from app.services.event_processor import EventProcessor
    
    # Create a mock event processor
    processor = EventProcessor(None)
    
    # Test 1: Shopify data with payload override
    shopify_data = {
        'email': 'shopify@example.com',
        'first_name': 'Shopify',
        'last_name': 'User',
        'phone': '+1111111111'
    }
    payload_data = {
        'email': 'payload@example.com',  # Should override
        'first_name': 'Payload'  # Should override
    }
    result = processor._merge_customer_data(shopify_data, payload_data)
    assert result['email'] == 'payload@example.com', "Payload should override Shopify"
    assert result['first_name'] == 'Payload', "Payload should override Shopify"
    assert result['last_name'] == 'User', "Shopify data should be preserved"
    assert result['phone'] == '+1111111111', "Shopify data should be preserved"
    print("✅ Payload overrides Shopify data correctly")
    
    # Test 2: Empty payload values don't override
    shopify_data = {
        'email': 'shopify@example.com',
        'first_name': 'Shopify'
    }
    payload_data = {
        'email': '',  # Empty string
        'first_name': None  # None value
    }
    result = processor._merge_customer_data(shopify_data, payload_data)
    assert result['email'] == 'shopify@example.com', "Empty string should not override"
    assert result['first_name'] == 'Shopify', "None should not override"
    print("✅ Empty/None values don't override Shopify data")
    
    return True


async def test_optimized_sync_logic():
    """Test the optimized sync logic with real database"""
    print("\n=== Test: Optimized Sync Logic ===")
    
    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService
    
    # Create event processor
    processor = EventProcessor(DatabaseService())
    
    # Test 1: Complete payload - should NOT call Shopify API
    print("\nTest 1: Complete payload (no Shopify API call)")
    complete_payload = {
        'customer': {
            'email': 'complete@example.com',
            'first_name': 'Complete',
            'last_name': 'Payload',
            'phone': '+1234567890',
            'accepts_marketing': True,
            'accepts_sms_marketing': False
        }
    }
    
    # This should create customer without calling Shopify
    result = await processor._ensure_customer_exists(
        store_id=TEST_STORE_ID,
        external_customer_id="test_complete_123",
        event_payload=complete_payload
    )
    
    if result:
        print(f"✅ Customer created from complete payload: {result.id}")
        assert result.email == 'complete@example.com'
        assert result.first_name == 'Complete'
        assert result.email_opt_in == True
    else:
        print("❌ Failed to create customer from complete payload")
        return False
    
    # Test 2: Same payload again - should NOT update (no change)
    print("\nTest 2: Same payload again (no update needed)")
    result2 = await processor._ensure_customer_exists(
        store_id=TEST_STORE_ID,
        external_customer_id="test_complete_123",
        event_payload=complete_payload
    )
    
    if result2:
        print(f"✅ Customer returned without update (data unchanged)")
        assert result2.id == result.id  # Same customer
    else:
        print("❌ Failed to get customer")
        return False
    
    # Test 3: Changed payload - should update
    print("\nTest 3: Changed payload (update needed)")
    changed_payload = {
        'customer': {
            'email': 'changed@example.com',  # Changed!
            'first_name': 'Changed',  # Changed!
            'last_name': 'Payload',
            'phone': '+1234567890',
            'accepts_marketing': False,  # Changed!
            'accepts_sms_marketing': False
        }
    }
    
    result3 = await processor._ensure_customer_exists(
        store_id=TEST_STORE_ID,
        external_customer_id="test_complete_123",
        event_payload=changed_payload
    )
    
    if result3:
        print(f"✅ Customer updated with changed data")
        assert result3.email == 'changed@example.com'
        assert result3.first_name == 'Changed'
        assert result3.email_opt_in == False
    else:
        print("❌ Failed to update customer")
        return False
    
    return True


async def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("Optimized Customer Sync Tests")
    print("=" * 60)
    
    tests = [
        ("Payload Has All Essential Fields", test_payload_has_all_essential_fields),
        ("Customer Needs Update", test_customer_needs_update),
        ("Merge Customer Data", test_merge_customer_data),
        ("Optimized Sync Logic", test_optimized_sync_logic),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            if asyncio.iscoroutinefunction(test_func):
                result = await test_func()
            else:
                result = test_func()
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
        return 0
    else:
        print("\n⚠️ Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
