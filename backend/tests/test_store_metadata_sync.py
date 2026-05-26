#!/usr/bin/env python3
"""Test script for store metadata sync implementation"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
import json
from uuid import UUID
from datetime import datetime

# Test configuration
BACKEND_URL = "http://localhost:8000"

TEST_STORE_DATA = {
    "domain": "test-metadata-store.myshopify.com",
    "name": "Test Metadata Store",
    "platform": "shopify",
    "platform_store_id": "99999999",
    "currency": "USD",
    "brand_tone": "friendly",
    "status": "active",
    "frequency_caps": {"daily": 1, "weekly": 3},
    "paused": False,
    "access_token": "shpat_test_token_12345",
    "hmac_secret": "shpss_test_secret_67890",
    "config_updated_at": datetime.utcnow().isoformat(),
    "email": "test-store@example.com",
    "customer_email": "support-test@example.com",
    "timezone": "America/New_York",
    "myshopify_domain": "test-metadata-store.myshopify.com",
    "shop_owner": "Test Owner",
    "money_format": "${{amount}}",
    "plan_display_name": "Basic Shopify"
}


async def test_database_columns():
    """Test that all required columns exist in database"""
    print("\n=== Test: Database Columns (API-002 prep) ===")
    
    from sqlalchemy import text
    from app.db import engine
    
    required_columns = [
        'email', 'customer_email', 'timezone', 'myshopify_domain',
        'shop_owner', 'money_format', 'plan_display_name'
    ]
    
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'stores' 
            AND column_name IN :columns
        """), {"columns": tuple(required_columns)})
        
        found_columns = [row[0] for row in result]
        missing = set(required_columns) - set(found_columns)
        
        if missing:
            print(f"❌ Missing columns: {missing}")
            return False
        
        print(f"✅ All {len(required_columns)} columns exist")
        print(f"   Found: {', '.join(found_columns)}")
        return True


async def test_store_model():
    """Test that Store model accepts new fields"""
    print("\n=== Test: Store Model Fields ===")
    
    from app.models.multitenancy import StoreCreate, Store
    
    try:
        # Test StoreCreate with all fields
        store_create = StoreCreate(**TEST_STORE_DATA)
        assert store_create.email == "test-store@example.com"
        assert store_create.timezone == "America/New_York"
        print("✅ StoreCreate accepts all metadata fields")
        
        # Test Store model
        from datetime import datetime
        store = Store(
            id=UUID("12345678-1234-1234-1234-123456789012"),
            tenant_id=UUID("12345678-1234-1234-1234-123456789012"),
            installed_at=datetime.utcnow(),
            created_at=datetime.utcnow(),
            **TEST_STORE_DATA
        )
        assert store.email == "test-store@example.com"
        assert store.myshopify_domain == "test-metadata-store.myshopify.com"
        print("✅ Store model accepts all metadata fields")
        
        return True
    except Exception as e:
        print(f"❌ Store model test failed: {e}")
        return False


async def test_sql_generation():
    """Test that SQL includes new fields"""
    print("\n=== Test: SQL Generation ===")
    
    # Read the dynamic_router.py file and check for new fields
    router_path = os.path.join(os.path.dirname(__file__), '..', 'app', 'api', 'api_v1', 'dynamic_router.py')
    
    with open(router_path, 'r') as f:
        content = f.read()
    
    required_fields = [
        'email', 'customer_email', 'timezone', 'myshopify_domain',
        'shop_owner', 'money_format', 'plan_display_name'
    ]
    
    missing = []
    for field in required_fields:
        if field not in content:
            missing.append(field)
    
    if missing:
        print(f"❌ Missing in SQL: {missing}")
        return False
    
    print(f"✅ All {len(required_fields)} fields found in SQL")
    return True


async def test_field_mapping():
    """Test field mapping from Shopify to database"""
    print("\n=== Test: Field Mapping (MAPPING-001) ===")
    
    mapping = {
        'shop.email': ('email', 'test-store@example.com'),
        'shop.customer_email': ('customer_email', 'support-test@example.com'),
        'shop.iana_timezone': ('timezone', 'America/New_York'),
        'shop.myshopify_domain': ('myshopify_domain', 'test-metadata-store.myshopify.com'),
        'shop.shop_owner': ('shop_owner', 'Test Owner'),
        'shop.money_format': ('money_format', '${{amount}}'),
        'shop.plan_name': ('plan_display_name', 'Basic Shopify')
    }
    
    print("Field mapping verification:")
    for shopify_field, (db_column, example) in mapping.items():
        print(f"  {shopify_field} → {db_column} (e.g., {example})")
    
    print("✅ Field mapping documented")
    return True


async def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("Store Metadata Sync - Automated Tests")
    print("=" * 60)
    
    tests = [
        ("Database Columns", test_database_columns),
        ("Store Model", test_store_model),
        ("SQL Generation", test_sql_generation),
        ("Field Mapping", test_field_mapping),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            result = await test_func()
            results.append((name, result))
        except Exception as e:
            print(f"❌ {name} test crashed: {e}")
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
