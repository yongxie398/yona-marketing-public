"""
Test Event Creation - The specific operation that was failing
"""
import asyncio
import aiohttp
import sys
from datetime import datetime

BASE_URL = "http://localhost:8000"

async def test_create_event():
    """Test creating an event via API"""
    print("\n🧪 Testing: Create Event via API")
    print("-" * 50)

    event_data = {
        "event_type": "checkouts/update",
        "store_id": "c26c1dad-faea-428e-8c88-6992b48e6135",
        "customer_id": None,
        "occurred_at": datetime.utcnow().isoformat(),
        "payload": {
            "test": True,
            "checkout_id": "test-checkout-123"
        }
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{BASE_URL}/api/v1/events",
            json=event_data
        ) as resp:
            if resp.status == 200:
                result = await resp.json()
                print(f"✅ PASS: Event created successfully")
                print(f"   Event ID: {result.get('id')}")
                print(f"   Event Type: {result.get('event_type')}")
                return True
            else:
                error = await resp.text()
                print(f"❌ FAIL: Status {resp.status}")
                print(f"   Error: {error[:200]}")
                return False

async def run_test():
    print("=" * 60)
    print("EVENT CREATION TEST")
    print("Testing the specific operation that was failing")
    print("=" * 60)

    try:
        success = await test_create_event()
    except Exception as e:
        print(f"❌ FAIL: {e}")
        success = False

    print("\n" + "=" * 60)
    if success:
        print("✅ EVENT CREATION TEST PASSED")
        print("No 'cursor already closed' error!")
    else:
        print("❌ EVENT CREATION TEST FAILED")
    print("=" * 60)

    return success

if __name__ == "__main__":
    success = asyncio.run(run_test())
    sys.exit(0 if success else 1)
