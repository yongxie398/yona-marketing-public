#!/usr/bin/env python3
"""
Integration test for customers/update event processing.
Uses real database - NO MOCKS.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import asyncio
from uuid import UUID, uuid4
from datetime import datetime, timezone
import time

TEST_STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


async def test_customer_update_with_real_db():
    """Test customers/update event processing with real database"""
    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService
    from app.models.customer import CustomerCreate
    
    print("=" * 70)
    print("Integration Test: customers/update Event Processing (Real DB)")
    print("=" * 70)
    
    db = DatabaseService()
    processor = EventProcessor(db)
    
    external_customer_id = f"{int(time.time())}"
    
    print(f"\n[Step 1] Creating test customer with external_id: {external_customer_id}")
    
    customer_create = CustomerCreate(
        store_id=UUID(TEST_STORE_ID),
        external_customer_id=external_customer_id,
        email="original@example.com",
        first_name="Original",
        last_name="Customer",
        email_opt_in=False,
        sms_opt_in=False
    )
    
    created_customer = await db.create_customer(customer_create)
    print(f"  Created customer: id={created_customer.id}, first_name={created_customer.first_name}, last_name={created_customer.last_name}")
    
    print("\n[Step 2] Sending first customers/update event")
    
    event_data_1 = {
        "id": str(uuid4()),
        "verb": "customers/update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "id": int(external_customer_id),
            "email": "updated1@example.com",
            "first_name": "UpdatedFirst",
            "last_name": "UpdatedLast",
            "phone": "+1234567890",
            "accepts_marketing": True,
            "created_at": "2026-05-14T15:35:45-04:00",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    }
    
    result_1 = await processor.process_event(event_data_1, TEST_STORE_ID)
    print(f"  Event result: {result_1}")
    
    print("\n[Step 3] Verifying customer was updated after first event")
    
    updated_customer_1 = await processor._get_customer_by_external_id(TEST_STORE_ID, external_customer_id)
    print(f"  Customer after first update:")
    print(f"    first_name: {updated_customer_1.first_name} (expected: UpdatedFirst)")
    print(f"    last_name: {updated_customer_1.last_name} (expected: UpdatedLast)")
    print(f"    email: {updated_customer_1.email} (expected: updated1@example.com)")
    
    assert updated_customer_1.first_name == "UpdatedFirst", f"first_name not updated! Got: {updated_customer_1.first_name}"
    assert updated_customer_1.last_name == "UpdatedLast", f"last_name not updated! Got: {updated_customer_1.last_name}"
    assert updated_customer_1.email == "updated1@example.com", f"email not updated! Got: {updated_customer_1.email}"
    print("  ✅ First update verified!")
    
    print("\n[Step 4] Sending second customers/update event (should NOT be skipped by dedup)")
    
    event_data_2 = {
        "id": str(uuid4()),
        "verb": "customers/update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "id": int(external_customer_id),
            "email": "updated2@example.com",
            "first_name": "SecondUpdate",
            "last_name": "SecondLast",
            "phone": "+9876543210",
            "accepts_marketing": False,
            "created_at": "2026-05-14T15:35:45-04:00",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    }
    
    result_2 = await processor.process_event(event_data_2, TEST_STORE_ID)
    print(f"  Event result: {result_2}")
    
    if result_2.get("message") == "Duplicate event skipped":
        print("  ❌ FAILED: Second event was skipped as duplicate!")
        print("  This means the fix did not work correctly.")
        return False
    
    print("\n[Step 5] Verifying customer was updated after second event")
    
    updated_customer_2 = await processor._get_customer_by_external_id(TEST_STORE_ID, external_customer_id)
    print(f"  Customer after second update:")
    print(f"    first_name: {updated_customer_2.first_name} (expected: SecondUpdate)")
    print(f"    last_name: {updated_customer_2.last_name} (expected: SecondLast)")
    print(f"    email: {updated_customer_2.email} (expected: updated2@example.com)")
    
    assert updated_customer_2.first_name == "SecondUpdate", f"first_name not updated on second event! Got: {updated_customer_2.first_name}"
    assert updated_customer_2.last_name == "SecondLast", f"last_name not updated on second event! Got: {updated_customer_2.last_name}"
    assert updated_customer_2.email == "updated2@example.com", f"email not updated on second event! Got: {updated_customer_2.email}"
    print("  ✅ Second update verified!")
    
    print("\n[Step 6] Sending third customers/update event (verifying dedup skip works)")
    
    event_data_3 = {
        "id": str(uuid4()),
        "verb": "customers/update",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "id": int(external_customer_id),
            "email": "updated3@example.com",
            "first_name": "ThirdUpdate",
            "last_name": "ThirdLast",
            "phone": "+1111111111",
            "accepts_marketing": True,
            "created_at": "2026-05-14T15:35:45-04:00",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    }
    
    result_3 = await processor.process_event(event_data_3, TEST_STORE_ID)
    print(f"  Event result: {result_3}")
    
    updated_customer_3 = await processor._get_customer_by_external_id(TEST_STORE_ID, external_customer_id)
    print(f"  Customer after third update:")
    print(f"    first_name: {updated_customer_3.first_name} (expected: ThirdUpdate)")
    print(f"    last_name: {updated_customer_3.last_name} (expected: ThirdLast)")
    
    assert updated_customer_3.first_name == "ThirdUpdate", f"first_name not updated on third event! Got: {updated_customer_3.first_name}"
    assert updated_customer_3.last_name == "ThirdLast", f"last_name not updated on third event! Got: {updated_customer_3.last_name}"
    print("  ✅ Third update verified!")
    
    print("\n" + "=" * 70)
    print("🎉 ALL TESTS PASSED!")
    print("=" * 70)
    print("\nSummary:")
    print("  ✅ customers/update events are NOT skipped by dedup")
    print("  ✅ first_name and last_name are correctly updated")
    print("  ✅ Multiple updates work correctly")
    
    return True


if __name__ == "__main__":
    try:
        success = asyncio.run(test_customer_update_with_real_db())
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
