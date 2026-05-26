"""
Comprehensive Integration Test
Tests all database operations that were fixed for "cursor already closed" errors
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uuid import uuid4, UUID
from datetime import datetime
from app.services.database_service import DatabaseService
from app.services.multitenancy_service import TenantService, StoreService
from app.models import TenantCreate, StoreCreate, CustomerCreate, StoreUpdate

# Test results
test_results = []

def log_test(name, success, details=""):
    status = "✅ PASS" if success else "❌ FAIL"
    test_results.append({"name": name, "success": success, "details": details})
    print(f"{status}: {name}")
    if details:
        print(f"   Details: {details}")

async def test_create_tenant():
    """Test creating a tenant"""
    try:
        tenant_data = TenantCreate(
            name=f"Test Tenant {uuid4().hex[:8]}",
            plan="starter",
            status="active"
        )
        tenant = await DatabaseService.create_tenant(tenant_data)
        log_test("Create Tenant", True, f"Tenant ID: {tenant.id}")
        return tenant.id
    except Exception as e:
        log_test("Create Tenant", False, str(e))
        return None

async def test_create_store(tenant_id: UUID):
    """Test creating a store"""
    try:
        store_data = StoreCreate(
            tenant_id=tenant_id,
            platform="shopify",
            platform_store_id=f"test-store-{uuid4().hex[:8]}",
            domain=f"test-{uuid4().hex[:8]}.myshopify.com",
            currency="USD",
            brand_tone="friendly",
            status="active",
            frequency_caps={"daily": 1, "weekly": 3},
            paused=False,
            name="Test Store",
            access_token="test_token",
            hmac_secret="test_secret",
            config_updated_at=datetime.utcnow()
        )
        store = await DatabaseService.create_store(store_data)
        log_test("Create Store", True, f"Store ID: {store.id}, Domain: {store.domain}")
        return store.id
    except Exception as e:
        log_test("Create Store", False, str(e))
        return None

async def test_get_store_by_domain(domain: str):
    """Test getting store by domain"""
    try:
        store = await DatabaseService.get_store_by_domain(domain)
        if store:
            log_test("Get Store by Domain", True, f"Found store: {store.domain}")
            return store
        else:
            log_test("Get Store by Domain", False, "Store not found")
            return None
    except Exception as e:
        log_test("Get Store by Domain", False, str(e))
        return None

async def test_update_store(store_id: UUID):
    """Test updating a store"""
    try:
        update_data = StoreUpdate(
            brand_tone="professional",
            frequency_caps={"daily": 2, "weekly": 5},
            config_updated_at=datetime.utcnow()
        )
        updated = await DatabaseService.update_store(store_id, update_data)
        if updated:
            log_test("Update Store", True, f"Updated brand_tone to: {updated.brand_tone}")
            return True
        else:
            log_test("Update Store", False, "Store not found")
            return False
    except Exception as e:
        log_test("Update Store", False, str(e))
        return False

async def test_create_customer(store_id: UUID):
    """Test creating a customer"""
    try:
        customer_data = CustomerCreate(
            store_id=store_id,
            platform_customer_id=f"customer-{uuid4().hex[:8]}",
            email=f"test-{uuid4().hex[:8]}@example.com",
            first_name="Test",
            last_name="Customer",
            phone="+1234567890",
            accepts_marketing=True,
            marketing_opt_in_at=datetime.utcnow(),
            total_orders=0,
            total_spent=0.0,
            avg_order_value=0.0,
            first_order_at=None,
            last_order_at=None,
            segment="new",
            tags=["test"],
            custom_attributes={},
            timezone="UTC"
        )
        customer = await DatabaseService.create_customer(customer_data)
        log_test("Create Customer", True, f"Customer ID: {customer.id}, Email: {customer.email}")
        return customer.id
    except Exception as e:
        log_test("Create Customer", False, str(e))
        return None

async def test_multitenancy_create_tenant():
    """Test multitenancy service create tenant"""
    try:
        tenant = await TenantService.create_tenant(
            name=f"MT Test Tenant {uuid4().hex[:8]}",
            plan="growth"
        )
        log_test("Multitenancy Create Tenant", True, f"Tenant ID: {tenant.id}")
        return tenant.id
    except Exception as e:
        log_test("Multitenancy Create Tenant", False, str(e))
        return None

async def test_multitenancy_create_store(tenant_id: UUID):
    """Test multitenancy service create store"""
    try:
        store = await StoreService.create_store(
            tenant_id=tenant_id,
            platform="shopify",
            platform_store_id=f"mt-store-{uuid4().hex[:8]}",
            domain=f"mt-test-{uuid4().hex[:8]}.myshopify.com",
            access_token="mt_test_token",
            name="MT Test Store",
            currency="USD"
        )
        log_test("Multitenancy Create Store", True, f"Store ID: {store.id}")
        return store.id
    except Exception as e:
        log_test("Multitenancy Create Store", False, str(e))
        return None

async def test_multitenancy_reactivate_store(store_id: UUID):
    """Test multitenancy service reactivate store"""
    try:
        # First uninstall
        await StoreService.uninstall_store(store_id)
        # Then reactivate
        store = await StoreService.reactivate_store_full(store_id)
        log_test("Multitenancy Reactivate Store", True, f"Store status: {store.status}")
        return True
    except Exception as e:
        log_test("Multitenancy Reactivate Store", False, str(e))
        return False

async def run_all_tests():
    """Run all integration tests"""
    print("=" * 60)
    print("COMPREHENSIVE INTEGRATION TEST")
    print("Testing all fixed 'cursor already closed' scenarios")
    print("=" * 60)
    print()

    # Test 1: Database Service - Create Tenant
    tenant_id = await test_create_tenant()
    print()

    if tenant_id:
        # Test 2: Database Service - Create Store
        store_id = await test_create_store(tenant_id)
        print()

        if store_id:
            # Test 3: Get Store by Domain
            store = await test_get_store_by_domain(f"test-{str(store_id)[:8]}.myshopify.com")
            print()

            # Test 4: Update Store
            await test_update_store(store_id)
            print()

            # Test 5: Create Customer
            await test_create_customer(store_id)
            print()

            # Test 6: Uninstall Store (DatabaseService)
            try:
                await DatabaseService.uninstall_store(store_id)
                log_test("Uninstall Store (DatabaseService)", True)
            except Exception as e:
                log_test("Uninstall Store (DatabaseService)", False, str(e))
            print()

    # Test 7: Multitenancy Service - Create Tenant
    mt_tenant_id = await test_multitenancy_create_tenant()
    print()

    if mt_tenant_id:
        # Test 8: Multitenancy Service - Create Store
        mt_store_id = await test_multitenancy_create_store(mt_tenant_id)
        print()

        if mt_store_id:
            # Test 9: Multitenancy Service - Reactivate Store
            await test_multitenancy_reactivate_store(mt_store_id)
            print()

    # Print Summary
    print("=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    passed = sum(1 for r in test_results if r["success"])
    failed = sum(1 for r in test_results if not r["success"])
    total = len(test_results)

    print(f"Total Tests: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print()

    if failed > 0:
        print("Failed Tests:")
        for r in test_results:
            if not r["success"]:
                print(f"  - {r['name']}: {r['details']}")

    print()
    print("=" * 60)
    if failed == 0:
        print("✅ ALL TESTS PASSED - No 'cursor already closed' errors!")
    else:
        print(f"❌ {failed} TEST(S) FAILED")
    print("=" * 60)

    return failed == 0

if __name__ == "__main__":
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
