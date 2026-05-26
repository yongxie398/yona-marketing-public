"""Test script to debug get_pending_plan_change service function"""
import os
import sys
import asyncio

# Add the parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uuid import UUID
from app.services.billing_service import BillingService

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

async def test_get_pending_plan_change():
    """Test the get_pending_plan_change function directly"""
    print(f"Testing get_pending_plan_change for store: {STORE_ID}")
    print("=" * 60)

    store_uuid = UUID(STORE_ID)
    result = await BillingService.get_pending_plan_change(store_uuid)

    print()
    print("=" * 60)
    if result:
        print("✅ Result returned:")
        print(f"   {result}")
    else:
        print("❌ Result is None")

if __name__ == "__main__":
    asyncio.run(test_get_pending_plan_change())
