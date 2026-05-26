#!/usr/bin/env python3
"""Test script for customer creation and update logic with legacy customer sync"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from uuid import UUID
from datetime import datetime

# Test configuration
TEST_STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"  # yona-prod store
TEST_CUSTOMER_ID = "1234567890"  # Mock external customer ID


async def test_customer_model_validation():
    """Test that customer model validation works"""
    print("\n=== Test: Customer Model Validation ===")
    
    from app.models.customer import CustomerCreate, CustomerUpdate
    
    # Test valid email
    try:
        customer = CustomerCreate(
            store_id=UUID(TEST_STORE_ID),
            external_customer_id="test123",
            email="test@example.com",
            first_name="John",
            last_name="Doe",
            phone="+1234567890",
            email_opt_in=True,
            sms_opt_in=False
        )
        print("✅ Valid customer created successfully")
    except Exception as e:
        print(f"❌ Failed to create valid customer: {e}")
        return False
    
    # Test invalid email
    try:
        customer = CustomerCreate(
            store_id=UUID(TEST_STORE_ID),
            external_customer_id="test123",
            email="invalid-email",
            first_name="John",
            last_name="Doe"
        )
        print("❌ Should have failed with invalid email")
        return False
    except ValueError as e:
        print(f"✅ Correctly rejected invalid email: {e}")
    
    # Test phone normalization
    customer = CustomerCreate(
        store_id=UUID(TEST_STORE_ID),
        external_customer_id="test123",
        email="test@example.com",
        phone="(123) 456-7890"
    )
    assert customer.phone == "1234567890", f"Phone not normalized: {customer.phone}"
    print("✅ Phone normalization works")
    
    return True


async def test_ensure_customer_exists_method():
    """Test that _ensure_customer_exists method exists in EventProcessor"""
    print("\n=== Test: _ensure_customer_exists Method Exists ===")
    
    from app.services.event_processor import EventProcessor
    
    # Check method exists
    assert hasattr(EventProcessor, '_ensure_customer_exists'), "Missing _ensure_customer_exists method"
    print("✅ _ensure_customer_exists method exists")
    
    assert hasattr(EventProcessor, '_fetch_customer_from_shopify_api'), "Missing _fetch_customer_from_shopify_api method"
    print("✅ _fetch_customer_from_shopify_api method exists")
    
    return True


async def test_database_constraints():
    """Test that database constraints are in place"""
    print("\n=== Test: Database Constraints ===")
    
    from sqlalchemy import text
    from app.db import engine
    
    with engine.connect() as conn:
        # Check updated_at column exists
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'customers' AND column_name = 'updated_at'
        """))
        assert result.fetchone() is not None, "updated_at column not found"
        print("✅ updated_at column exists")
        
        # Check unique constraint exists
        result = conn.execute(text("""
            SELECT constraint_name 
            FROM information_schema.table_constraints 
            WHERE table_name = 'customers' AND constraint_name = 'unique_customer_per_store'
        """))
        assert result.fetchone() is not None, "unique_customer_per_store constraint not found"
        print("✅ unique_customer_per_store constraint exists")
        
        # Check index exists
        result = conn.execute(text("""
            SELECT indexname 
            FROM pg_indexes 
            WHERE tablename = 'customers' AND indexname = 'idx_customers_external_customer_id'
        """))
        assert result.fetchone() is not None, "idx_customers_external_customer_id index not found"
        print("✅ idx_customers_external_customer_id index exists")
    
    return True


async def test_update_customer_return_value():
    """Test that update_customer returns correct field mapping"""
    print("\n=== Test: update_customer Return Value ===")
    
    from app.services.database_service import DatabaseService
    from app.models.customer import CustomerCreate, CustomerUpdate
    
    # Create a test customer
    test_customer = CustomerCreate(
        store_id=UUID(TEST_STORE_ID),
        external_customer_id=f"test_{datetime.now().timestamp()}",
        email="test_return@example.com",
        first_name="Test",
        last_name="Return",
        phone="+1234567890",
        email_opt_in=True,
        sms_opt_in=True
    )
    
    created = await DatabaseService.create_customer(test_customer)
    print(f"✅ Created test customer: {created.id}")
    
    # Update the customer
    update_data = CustomerUpdate(
        first_name="Updated",
        phone="+9876543210"
    )
    
    updated = await DatabaseService.update_customer(created.id, update_data)
    
    # Verify all fields are correctly mapped
    assert updated.id == created.id, "ID mismatch"
    assert updated.store_id == created.store_id, "store_id mismatch"
    assert updated.external_customer_id == created.external_customer_id, "external_customer_id mismatch"
    assert updated.email == created.email, "email mismatch"
    assert updated.first_name == "Updated", f"first_name not updated: {updated.first_name}"
    assert updated.last_name == created.last_name, "last_name mismatch"
    assert updated.phone == "+9876543210", f"phone not updated: {updated.phone}"
    assert updated.email_opt_in == created.email_opt_in, "email_opt_in mismatch"
    assert updated.sms_opt_in == created.sms_opt_in, "sms_opt_in mismatch"
    assert updated.created_at is not None, "created_at is None"
    assert updated.updated_at is not None, "updated_at is None"
    
    print("✅ update_customer return value has correct field mapping")
    
    return True


async def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("Customer Sync Logic Tests")
    print("=" * 60)
    
    tests = [
        ("Customer Model Validation", test_customer_model_validation),
        ("Ensure Customer Exists Method", test_ensure_customer_exists_method),
        ("Database Constraints", test_database_constraints),
        ("Update Customer Return Value", test_update_customer_return_value),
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
        return 0
    else:
        print("\n⚠️ Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(run_all_tests())
    sys.exit(exit_code)
