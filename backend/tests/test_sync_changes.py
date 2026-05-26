#!/usr/bin/env python3
"""Unit tests for Shopify sync changes"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from uuid import UUID
from app.models.customer import CustomerCreate, CustomerUpdate, CustomerBase
from app.models.multitenancy import StoreCreate, StoreUpdate, StoreBase


def test_customer_models():
    """Test that customer models have phone and sms_opt_in fields"""
    print("Testing Customer models...")
    
    # Test CustomerCreate
    customer = CustomerCreate(
        store_id=UUID("12345678-1234-1234-1234-123456789012"),
        external_customer_id="12345",
        email="test@example.com",
        first_name="John",
        last_name="Doe",
        phone="+1234567890",
        email_opt_in=True,
        sms_opt_in=True
    )
    assert customer.phone == "+1234567890", "Phone field not working"
    assert customer.sms_opt_in == True, "SMS opt-in field not working"
    print("  ✅ CustomerCreate has phone and sms_opt_in fields")
    
    # Test CustomerUpdate
    update = CustomerUpdate(
        phone="+0987654321",
        sms_opt_in=False
    )
    assert update.phone == "+0987654321", "Phone update not working"
    assert update.sms_opt_in == False, "SMS opt-in update not working"
    print("  ✅ CustomerUpdate has phone and sms_opt_in fields")
    
    # Test CustomerBase
    base = CustomerBase(
        store_id=UUID("12345678-1234-1234-1234-123456789012"),
        external_customer_id="12345",
        phone="+1111111111",
        sms_opt_in=True
    )
    assert base.phone == "+1111111111", "Phone in base not working"
    assert base.sms_opt_in == True, "SMS opt-in in base not working"
    print("  ✅ CustomerBase has phone and sms_opt_in fields")


def test_store_models():
    """Test that store models have new fields"""
    print("\nTesting Store models...")
    
    # Test StoreCreate
    store = StoreCreate(
        tenant_id=UUID("12345678-1234-1234-1234-123456789012"),
        platform_store_id="12345",
        name="Test Store",
        email="store@example.com",
        customer_email="support@example.com",
        timezone="America/New_York",
        myshopify_domain="test-store.myshopify.com",
        shop_owner="John Doe",
        money_format="${{amount}}",
        plan_display_name="Basic Shopify"
    )
    assert store.email == "store@example.com", "Email field not working"
    assert store.timezone == "America/New_York", "Timezone field not working"
    assert store.myshopify_domain == "test-store.myshopify.com", "Myshopify domain field not working"
    print("  ✅ StoreCreate has all new fields")
    
    # Test StoreUpdate
    update = StoreUpdate(
        name="Updated Store",
        email="new@example.com",
        timezone="Europe/London"
    )
    assert update.email == "new@example.com", "Email update not working"
    assert update.timezone == "Europe/London", "Timezone update not working"
    print("  ✅ StoreUpdate has all new fields")
    
    # Test StoreBase
    base = StoreBase(
        platform_store_id="12345",
        email="base@example.com",
        timezone="Asia/Tokyo",
        plan_display_name="Advanced Shopify"
    )
    assert base.email == "base@example.com", "Email in base not working"
    assert base.timezone == "Asia/Tokyo", "Timezone in base not working"
    print("  ✅ StoreBase has all new fields")


def test_event_processor_imports():
    """Test that event processor can import and has required methods"""
    print("\nTesting Event Processor...")
    
    from app.services.event_processor import EventProcessor
    
    # Check that _handle_customer_update exists
    assert hasattr(EventProcessor, '_handle_customer_update'), "Missing _handle_customer_update method"
    print("  ✅ _handle_customer_update method exists")
    
    # Check that _handle_shop_update exists
    assert hasattr(EventProcessor, '_handle_shop_update'), "Missing _handle_shop_update method"
    print("  ✅ _handle_shop_update method exists")


def test_database_service_methods():
    """Test that database service has required methods"""
    print("\nTesting Database Service...")
    
    from app.services.database_service import DatabaseService
    
    # Check that update_customer exists
    assert hasattr(DatabaseService, 'update_customer'), "Missing update_customer method"
    print("  ✅ update_customer method exists")
    
    # Check that update_store exists
    assert hasattr(DatabaseService, 'update_store'), "Missing update_store method"
    print("  ✅ update_store method exists")
    
    # Check that create_customer exists
    assert hasattr(DatabaseService, 'create_customer'), "Missing create_customer method"
    print("  ✅ create_customer method exists")
    
    # Check that create_store exists
    assert hasattr(DatabaseService, 'create_store'), "Missing create_store method"
    print("  ✅ create_store method exists")


if __name__ == "__main__":
    print("=" * 60)
    print("Running Shopify Sync Changes Unit Tests")
    print("=" * 60)
    
    try:
        test_customer_models()
        test_store_models()
        test_event_processor_imports()
        test_database_service_methods()
        
        print("\n" + "=" * 60)
        print("🎉 All unit tests passed!")
        print("=" * 60)
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
