"""
Test script to verify store_billing_summaries is created on store reactivation.
Uses the actual local database - no mocking.
"""
import asyncio
import os
import sys
from datetime import datetime, timezone
from uuid import UUID, uuid4

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.multitenancy_service import StoreService
from app.models.multitenancy import StoreCreate


async def test_billing_summary_created_on_reactivation():
    """Test that billing summary is created when a store is reactivated."""
    print("=" * 70)
    print("Testing: Billing Summary Creation on Store Reactivation")
    print("=" * 70)
    
    # Test store details
    test_domain = f"test-store-{uuid4().hex[:8]}.myshopify.com"
    test_store_id = None
    
    try:
        with Session(engine) as session:
            # Step 1: Create a test tenant
            print("\n[Step 1] Creating test tenant...")
            tenant_result = session.execute(
                text("""
                    INSERT INTO tenants (name, plan, status, created_at)
                    VALUES (:name, :plan, :status, NOW())
                    RETURNING id
                """),
                {
                    "name": f"Test Tenant {test_domain}",
                    "plan": "free",
                    "status": "active"
                }
            )
            tenant_id = tenant_result.fetchone()[0]
            print(f"  ✓ Created tenant: {tenant_id}")
            
            # Step 2: Create a test store with 'uninstalled' status
            print("\n[Step 2] Creating test store with 'uninstalled' status...")
            store_result = session.execute(
                text("""
                    INSERT INTO stores (
                        tenant_id, platform, platform_store_id, domain, currency, 
                        brand_tone, status, frequency_caps, paused, 
                        installed_at, created_at, name, access_token, hmac_secret,
                        email, customer_email, timezone, myshopify_domain, 
                        shop_owner, money_format, plan_display_name
                    )
                    VALUES (
                        :tenant_id, 'shopify', :platform_store_id, :domain, 'USD',
                        'friendly', 'uninstalled', '{"daily": 1, "weekly": 3}', false,
                        NOW(), NOW(), :name, 'test_token', 'test_secret',
                        'test@example.com', 'customer@example.com', 'America/New_York', :domain,
                        'Test Owner', '$', 'Basic Shopify'
                    )
                    RETURNING id
                """),
                {
                    "tenant_id": str(tenant_id),
                    "platform_store_id": f"test_{uuid4().hex[:8]}",
                    "domain": test_domain,
                    "name": f"Test Store {test_domain}"
                }
            )
            test_store_id = store_result.fetchone()[0]
            session.commit()
            print(f"  ✓ Created store: {test_store_id}")
            print(f"  ✓ Status: uninstalled")
            
            # Step 3: Verify no billing summary exists
            print("\n[Step 3] Checking billing summary before reactivation...")
            result = session.execute(
                text("SELECT COUNT(*) FROM store_billing_summaries WHERE store_id = :store_id"),
                {"store_id": test_store_id}
            )
            count_before = result.scalar()
            print(f"  ✓ Billing summaries count: {count_before}")
            
            if count_before > 0:
                print("  ⚠️ Warning: Billing summary already exists (unexpected)")
        
        # Step 4: Reactivate the store using StoreService
        print("\n[Step 4] Reactivating store using StoreService.reactivate_store_full()...")
        
        # Create StoreCreate-like object for the update
        class StoreUpdateData:
            def __init__(self):
                self.access_token = "new_access_token"
                self.hmac_secret = "new_hmac_secret"
                self.email = "updated@example.com"
                self.customer_email = "customer_updated@example.com"
                self.timezone = "America/Los_Angeles"
                self.myshopify_domain = test_domain
                self.shop_owner = "Updated Owner"
                self.money_format = "$"
                self.plan_display_name = "Shopify Plus"
        
        store_data = StoreUpdateData()
        # test_store_id is already a UUID object from the database
        reactivated_store = await StoreService.reactivate_store_full(
            test_store_id if isinstance(test_store_id, UUID) else UUID(test_store_id), 
            store_data
        )
        
        print(f"  ✓ Store reactivated: {reactivated_store.id}")
        print(f"  ✓ New status: {reactivated_store.status}")
        
        # Step 5: Verify billing summary was created
        print("\n[Step 5] Verifying billing summary was created...")
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, billing_period_start, billing_period_end, 
                           free_tier_remaining, status, created_at
                    FROM store_billing_summaries 
                    WHERE store_id = :store_id
                """),
                {"store_id": test_store_id}
            )
            summary = result.fetchone()
            
            if summary:
                print(f"  ✓ Billing summary created!")
                print(f"    - ID: {summary[0]}")
                print(f"    - Period: {summary[1]} to {summary[2]}")
                print(f"    - Free Tier: ${summary[3]}")
                print(f"    - Status: {summary[4]}")
                print(f"    - Created: {summary[5]}")
            else:
                print(f"  ❌ FAILED: No billing summary found after reactivation!")
                return False
        
        print("\n" + "=" * 70)
        print("✅ TEST PASSED: Billing summary is created on store reactivation")
        print("=" * 70)
        return True
        
    except Exception as e:
        print(f"\n❌ TEST FAILED with error: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # Cleanup: Delete test data
        if test_store_id:
            print(f"\n[Cleanup] Removing test data...")
            with Session(engine) as session:
                # Delete billing summary
                session.execute(
                    text("DELETE FROM store_billing_summaries WHERE store_id = :store_id"),
                    {"store_id": test_store_id}
                )
                # Delete store
                session.execute(
                    text("DELETE FROM stores WHERE id = :store_id"),
                    {"store_id": test_store_id}
                )
                # Delete tenant (find by domain pattern)
                session.execute(
                    text("DELETE FROM tenants WHERE name LIKE :pattern"),
                    {"pattern": f"%Test Tenant {test_domain}%"}
                )
                session.commit()
                print("  ✓ Test data cleaned up")


async def test_billing_summary_created_on_metadata_update():
    """Test that billing summary is created when a store is updated with metadata."""
    print("\n" + "=" * 70)
    print("Testing: Billing Summary Creation on Store Metadata Update")
    print("=" * 70)
    
    # Test store details
    test_domain = f"test-store-{uuid4().hex[:8]}.myshopify.com"
    test_store_id = None
    
    try:
        with Session(engine) as session:
            # Step 1: Create a test tenant
            print("\n[Step 1] Creating test tenant...")
            tenant_result = session.execute(
                text("""
                    INSERT INTO tenants (name, plan, status, created_at)
                    VALUES (:name, :plan, :status, NOW())
                    RETURNING id
                """),
                {
                    "name": f"Test Tenant {test_domain}",
                    "plan": "free",
                    "status": "active"
                }
            )
            tenant_id = tenant_result.fetchone()[0]
            print(f"  ✓ Created tenant: {tenant_id}")
            
            # Step 2: Create a test store with 'active' status (simulating reinstall without uninstall)
            print("\n[Step 2] Creating test store with 'active' status...")
            store_result = session.execute(
                text("""
                    INSERT INTO stores (
                        tenant_id, platform, platform_store_id, domain, currency, 
                        brand_tone, status, frequency_caps, paused, 
                        installed_at, created_at, name, access_token, hmac_secret,
                        email, customer_email, timezone, myshopify_domain, 
                        shop_owner, money_format, plan_display_name
                    )
                    VALUES (
                        :tenant_id, 'shopify', :platform_store_id, :domain, 'USD',
                        'friendly', 'active', '{"daily": 1, "weekly": 3}', false,
                        NOW(), NOW(), :name, 'test_token', 'test_secret',
                        'test@example.com', 'customer@example.com', 'America/New_York', :domain,
                        'Test Owner', '$', 'Basic Shopify'
                    )
                    RETURNING id
                """),
                {
                    "tenant_id": str(tenant_id),
                    "platform_store_id": f"test_{uuid4().hex[:8]}",
                    "domain": test_domain,
                    "name": f"Test Store {test_domain}"
                }
            )
            test_store_id = store_result.fetchone()[0]
            session.commit()
            print(f"  ✓ Created store: {test_store_id}")
            print(f"  ✓ Status: active")
            
            # Step 3: Verify no billing summary exists
            print("\n[Step 3] Checking billing summary before update...")
            result = session.execute(
                text("SELECT COUNT(*) FROM store_billing_summaries WHERE store_id = :store_id"),
                {"store_id": test_store_id}
            )
            count_before = result.scalar()
            print(f"  ✓ Billing summaries count: {count_before}")
        
        # Step 4: Update store with metadata using StoreService
        print("\n[Step 4] Updating store using StoreService.update_store_with_metadata()...")
        
        class StoreUpdateData:
            def __init__(self):
                self.access_token = "new_access_token"
                self.hmac_secret = "new_hmac_secret"
                self.email = "updated@example.com"
                self.customer_email = "customer_updated@example.com"
                self.timezone = "America/Los_Angeles"
                self.myshopify_domain = test_domain
                self.shop_owner = "Updated Owner"
                self.money_format = "$"
                self.plan_display_name = "Shopify Plus"
        
        store_data = StoreUpdateData()
        # test_store_id is already a UUID object from the database
        updated_store = await StoreService.update_store_with_metadata(
            test_store_id if isinstance(test_store_id, UUID) else UUID(test_store_id), 
            store_data
        )
        
        print(f"  ✓ Store updated: {updated_store.id}")
        
        # Step 5: Verify billing summary was created
        print("\n[Step 5] Verifying billing summary was created...")
        with Session(engine) as session:
            result = session.execute(
                text("""
                    SELECT id, billing_period_start, billing_period_end, 
                           free_tier_remaining, status, created_at
                    FROM store_billing_summaries 
                    WHERE store_id = :store_id
                """),
                {"store_id": test_store_id}
            )
            summary = result.fetchone()
            
            if summary:
                print(f"  ✓ Billing summary created!")
                print(f"    - ID: {summary[0]}")
                print(f"    - Period: {summary[1]} to {summary[2]}")
                print(f"    - Free Tier: ${summary[3]}")
                print(f"    - Status: {summary[4]}")
                print(f"    - Created: {summary[5]}")
            else:
                print(f"  ❌ FAILED: No billing summary found after update!")
                return False
        
        print("\n" + "=" * 70)
        print("✅ TEST PASSED: Billing summary is created on store metadata update")
        print("=" * 70)
        return True
        
    except Exception as e:
        print(f"\n❌ TEST FAILED with error: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # Cleanup: Delete test data
        if test_store_id:
            print(f"\n[Cleanup] Removing test data...")
            with Session(engine) as session:
                # Delete billing summary
                session.execute(
                    text("DELETE FROM store_billing_summaries WHERE store_id = :store_id"),
                    {"store_id": test_store_id}
                )
                # Delete store
                session.execute(
                    text("DELETE FROM stores WHERE id = :store_id"),
                    {"store_id": test_store_id}
                )
                # Delete tenant
                session.execute(
                    text("DELETE FROM tenants WHERE name LIKE :pattern"),
                    {"pattern": f"%Test Tenant {test_domain}%"}
                )
                session.commit()
                print("  ✓ Test data cleaned up")


async def main():
    """Run all tests."""
    print("\n" + "=" * 70)
    print("STORE BILLING SUMMARY FIX - DATABASE TEST")
    print("Using local database - NO MOCKING")
    print("=" * 70)
    
    results = []
    
    # Test 1: Reactivation
    result1 = await test_billing_summary_created_on_reactivation()
    results.append(("Reactivation Test", result1))
    
    # Test 2: Metadata Update
    result2 = await test_billing_summary_created_on_metadata_update()
    results.append(("Metadata Update Test", result2))
    
    # Summary
    print("\n" + "=" * 70)
    print("TEST SUMMARY")
    print("=" * 70)
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"  {status}: {test_name}")
    
    all_passed = all(r[1] for r in results)
    print("\n" + "=" * 70)
    if all_passed:
        print("🎉 ALL TESTS PASSED!")
    else:
        print("⚠️ SOME TESTS FAILED")
    print("=" * 70)
    
    return all_passed


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
