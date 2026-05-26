"""Test script for creating app credit via Partner API"""
import asyncio
import sys
from sqlalchemy.orm import Session
from app.db import engine
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService

async def test_create_app_credit():
    print("=== Test 4: App Credit Creation via Partner API ===")
    
    with Session(engine) as session:
        # Get a store with numeric platform_store_id
        store = session.query(Store).filter(
            Store.platform_store_id.isnot(None)
        ).filter(
            Store.platform_store_id.regexp_match('^[0-9]+$')
        ).first()
        
        if not store:
            print("No store with numeric platform_store_id found")
            return False
        
        print(f"Creating test app credit for store: {store.domain}")
        print(f"Store ID: {store.id}")
        
        result = await ShopifyBillingService.create_app_credit(
            store_id=store.id,
            amount=1.00,  # Small test amount
            description="Test app credit via Partner API",
            test=True
        )
        
        print(f"\nResult: {result}")
        
        if result.get("success") and result.get("api_method") == "partner_api":
            print("\n✓ Test 4: PASSED - Partner API credit creation successful")
            print(f"Credit ID: {result.get('credit_id')}")
            return True
        else:
            print("\n✗ Test 4: FAILED")
            print(f"Error: {result.get('error')}")
            return False

if __name__ == "__main__":
    success = asyncio.run(test_create_app_credit())
    sys.exit(0 if success else 1)
