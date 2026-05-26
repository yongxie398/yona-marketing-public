"""Test script for Admin API connectivity"""
import asyncio
from sqlalchemy.orm import Session
from app.db import engine
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService

async def test_admin_api():
    print("=== Testing Admin API Connectivity ===")
    with Session(engine) as session:
        store = session.query(Store).filter(Store.domain != None).first()
        if not store:
            print("No store found")
            return False
        
        print(f"Testing with store: {store.domain}")
        try:
            result = await ShopifyBillingService.get_shop_info(
                shop_domain=store.domain,
                access_token=store.access_token
            )
            print("Admin API: SUCCESS")
            shop_info = result.get("shop", {})
            print(f"Shop name: {shop_info.get('name')}")
            print(f"Shop ID: {shop_info.get('id')}")
            return True
        except Exception as e:
            print(f"Admin API: FAILED - {e}")
            import traceback
            traceback.print_exc()
            return False

if __name__ == "__main__":
    success = asyncio.run(test_admin_api())
    exit(0 if success else 1)
