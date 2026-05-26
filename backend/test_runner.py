#!/usr/bin/env python3
"""
Yona Marketing Integration Test Runner
Actually runs integration tests and verifies the system
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_imports():
    """Test 1: Verify all imports work"""
    print("🧪 Test 1: Testing imports...")
    
    try:
        # Test core imports
        from app.core.config import settings
        print("  ✅ Config loaded")
        
        from app.db import engine
        print("  ✅ Database engine loaded")
        
        # Test model imports
        from app.models import Tenant, Store, Customer, Product, Order
        from app.models import Event, AIContext, AIDecision, FatigueState
        from app.models import Message, RevenueAttribution
        print("  ✅ All models imported")
        
        # Test service imports
        from app.services.database_service import DatabaseService
        print("  ✅ Database service imported")
        
        # Test API imports
        from app.api.api_v1.endpoints.admin import router
        print("  ✅ PRD API router imported")
        
        return True
    except Exception as e:
        print(f"  ❌ Import failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_database_connection():
    """Test 2: Verify database connectivity"""
    print("\n🧪 Test 2: Testing database connection...")
    
    try:
        from app.db import engine
        from sqlalchemy import text
        
        # Test basic connection
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            if result.fetchone()[0] == 1:
                print("  ✅ Database connection successful")
            
            # Check tables
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]
            
            print(f"  ✅ Found {len(tables)} tables in database")
            
            # Show first few tables
            if tables:
                print(f"     Sample: {', '.join(tables[:5])}")
            
            return True
    except Exception as e:
        print(f"  ❌ Database connection failed: {e}")
        return False


def test_models_schema():
    """Test 3: Verify model structure"""
    print("\n🧪 Test 3: Testing model structure...")
    
    try:
        from app.models.multitenancy import TenantCreate, StoreCreate
        from app.models.customer import CustomerCreate
        from app.models.event import EventCreate
        from app.models.ai_engine import AIContextCreate, AIDecisionCreate, FatigueStateCreate
        from app.models.communication import MessageCreate
        
        # Create test instances
        tenant = TenantCreate(
            name="Test Tenant",
            plan="premium",
            status="active"
        )
        print("  ✅ Tenant model works")
        
        store = StoreCreate(
            tenant_id="00000000-0000-0000-0000-000000000000",
            platform="shopify",
            platform_store_id="test_123",
            domain="test.shopify.com",
            currency="USD",
            brand_tone="Professional",
            status="active"
        )
        print("  ✅ Store model works")
        
        customer = CustomerCreate(
            store_id="00000000-0000-0000-0000-000000000000",
            external_customer_id="customer_123",
            email="test@example.com",
            first_name="John",
            last_name="Doe",
            marketing_opt_in=True
        )
        print("  ✅ Customer model works")
        
        return True
    except Exception as e:
        print(f"  ❌ Model test failed: {e}")
        return False


def test_api_structure():
    """Test 4: Verify API structure"""
    print("\n🧪 Test 4: Testing API structure...")
    
    try:
        from app.api.api_v1.endpoints.admin import router
        
        routes = []
        for route in router.routes:
            if hasattr(route, 'path'):
                routes.append(route.path)
        
        # Count PRD endpoints
        prd_endpoints = [r for r in routes if r.startswith('/prd/')]
        
        print(f"  ✅ Found {len(prd_endpoints)} PRD endpoints")
        print(f"  ✅ Found {len(routes)} total endpoints")
        
        # Check for key endpoints
        key_endpoints = ['/prd/tenants', '/prd/stores', '/prd/customers', 
                        '/prd/events', '/prd/health']
        
        for endpoint in key_endpoints:
            if endpoint in routes:
                print(f"     ✅ {endpoint}")
            else:
                print(f"     ❌ {endpoint} missing")
        
        return len(prd_endpoints) > 0
    except Exception as e:
        print(f"  ❌ API test failed: {e}")
        return False


def test_database_service():
    """Test 5: Verify database service methods"""
    print("\n🧪 Test 5: Testing database service...")
    
    try:
        from app.services.database_service import DatabaseService
        
        # Check for key methods
        methods = [
            'create_tenant', 'get_tenant', 
            'create_store', 'get_store',
            'create_customer', 'get_customer',
            'create_event', 'create_ai_context',
            'create_ai_decision', 'update_fatigue_state',
            'create_message', 'health_check'
        ]
        
        available = 0
        for method in methods:
            if hasattr(DatabaseService, method):
                available += 1
        
        print(f"  ✅ {available}/{len(methods)} database methods available")
        
        return available >= len(methods) * 0.8  # 80% coverage
    except Exception as e:
        print(f"  ❌ Database service test failed: {e}")
        return False


def main():
    """Run all integration tests"""
    print("🚀 Yona Marketing Integration Test Suite")
    print("=" * 60)
    
    tests = [
        ("Imports", test_imports),
        ("Database Connection", test_database_connection),
        ("Models Schema", test_models_schema),
        ("API Structure", test_api_structure),
        ("Database Service", test_database_service)
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"  ❌ {test_name} failed with error: {e}")
            results.append((test_name, False))
    
    # Print summary
    print("\n" + "=" * 60)
    print("📊 Test Results Summary")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name:<20} {status}")
    
    print(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All integration tests passed!")
        print("System is ready for end-to-end testing and deployment.")
        return True
    else:
        print(f"\n⚠️  {total - passed} tests failed.")
        print("Please fix the issues before proceeding.")
        return False


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTests interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nUnexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)