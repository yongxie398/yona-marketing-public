"""
Trigger Checkout Abandoned Campaign - Full Flow with Event Processor

This script triggers the campaign through the complete flow:
1. Creates a checkout_started event
2. Processes the event through the event processor (which calls AI decision engine + scheduler)
3. The scheduler then executes the campaign
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"


async def get_customer_info(customer_id: str, store_id: str):
    """Get customer information"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, email_opt_in
                FROM customers
                WHERE id = :customer_id
                AND store_id = :store_id
            """),
            {"customer_id": customer_id, "store_id": store_id}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": row[1],
                "first_name": row[2] or "Test",
                "last_name": row[3] or "Customer",
                "email_opt_in": row[4] if row[4] is not None else True
            }
        return None


async def create_and_process_checkout_event():
    """Create a checkout_started event and process it through the event processor"""
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    from app.services.event_processor import EventProcessor
    
    print("=" * 80)
    print("TRIGGERING CHECKOUT ABANDONED CAMPAIGN - FULL FLOW")
    print("=" * 80)
    
    # Get customer info
    customer = await get_customer_info(CUSTOMER_ID, STORE_ID)
    if not customer:
        print(f"❌ Customer not found: {CUSTOMER_ID}")
        return
    
    print(f"\nCustomer Info:")
    print(f"   ID: {customer['id']}")
    print(f"   Email: {customer['email']}")
    print(f"   Name: {customer['first_name']} {customer['last_name']}")
    print(f"   Email Opt-in: {customer['email_opt_in']}")
    
    # Create checkout_started event with proper payload
    # The event timestamp is 2 hours ago to bypass the 1-hour inactivity rule
    occurred_at = datetime.now(timezone.utc) - timedelta(hours=2)
    
    payload = {
        "customer": {
            "id": CUSTOMER_ID,
            "email": customer['email'],
            "first_name": customer['first_name'],
            "last_name": customer['last_name']
        },
        "line_items": [
            {
                "id": "line_item_1",
                "product_id": "prod_123",
                "variant_id": "var_123",
                "title": "Premium Yoga Mat",
                "variant_title": "Purple / Large",
                "quantity": 1,
                "price": "59.99",
                "image": "https://via.placeholder.com/300"
            },
            {
                "id": "line_item_2",
                "product_id": "prod_456",
                "variant_id": "var_456",
                "title": "Resistance Bands Set",
                "variant_title": "Heavy",
                "quantity": 2,
                "price": "24.99",
                "image": "https://via.placeholder.com/300"
            }
        ],
        "subtotal_price": "109.97",
        "total_price": "119.97",
        "currency": "USD",
        "abandoned_checkout_url": f"https://yona-prod.myshopify.com/checkouts/{uuid4()}",
        "checkout_id": str(uuid4())
    }
    
    print(f"\n📝 Creating checkout_started event...")
    print(f"   Occurred At: {occurred_at} (2 hours ago)")
    print(f"   Cart Value: $119.97")
    print(f"   Items: {len(payload['line_items'])}")
    
    event_data = EventCreateInternal(
        store_id=UUID(STORE_ID),
        customer_id=UUID(CUSTOMER_ID),
        event_type="checkout_started",
        occurred_at=occurred_at,
        payload=payload
    )
    
    try:
        event_record = await DatabaseService.create_event(event_data)
        print(f"✅ Event created: {event_record.id}")
    except Exception as e:
        print(f"❌ Failed to create event: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Process the event through the event processor
    print(f"\n🔄 Processing event through Event Processor...")
    
    try:
        processor = EventProcessor(DatabaseService)
        await processor.process_event(event_record)
        print(f"✅ Event processed successfully!")
    except Exception as e:
        print(f"❌ Error processing event: {e}")
        import traceback
        traceback.print_exc()


async def check_results():
    """Check the results"""
    with Session(engine) as session:
        print(f"\n📊 Checking Results:")
        print("-" * 40)
        
        # Check ai_decisions
        result = session.execute(
            text("""
                SELECT id, decision_type, campaign_type, scheduled_at, decision_reason, created_at
                FROM ai_decisions
                WHERE store_id = :store_id
                ORDER BY created_at DESC
                LIMIT 1
            """),
            {"store_id": STORE_ID}
        )
        row = result.fetchone()
        if row:
            print(f"AI Decision:")
            print(f"   ID: {row[0]}")
            print(f"   Type: {row[1]} | Campaign: {row[2]}")
            print(f"   Scheduled: {row[3]}")
        else:
            print("No AI decisions found")
        
        # Check campaign_execution
        result = session.execute(
            text("""
                SELECT id, status, scheduled_at, executed_at, error_message
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 1
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        row = result.fetchone()
        if row:
            print(f"\nCampaign Execution:")
            print(f"   ID: {row[0]}")
            print(f"   Status: {row[1]}")
            print(f"   Scheduled: {row[2]}")
            print(f"   Executed: {row[3]}")
            if row[4]:
                print(f"   Error: {row[4]}")
        else:
            print("\nNo campaign execution records found")
        
        # Check messages
        result = session.execute(
            text("""
                SELECT id, status, sent_at, created_at
                FROM messages
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 1
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        row = result.fetchone()
        if row:
            print(f"\nMessage:")
            print(f"   ID: {row[0]}")
            print(f"   Status: {row[1]}")
            print(f"   Sent At: {row[2]}")
        else:
            print("\nNo messages found")


async def main():
    """Main function"""
    # Step 1: Create and process checkout event
    await create_and_process_checkout_event()
    
    # Step 2: Check results
    await check_results()
    
    print("\n" + "=" * 80)
    print("NEXT STEPS")
    print("=" * 80)
    print("""
1. The event has been processed through the full flow
2. AI decision engine made a decision
3. If decision was 'send', the scheduler was called
4. Check campaign_execution table for status
5. The scheduler will process pending campaigns and send emails

To check scheduler status:
   GET /api/v1/scheduler/scheduled

To manually trigger scheduler:
   POST /api/v1/scheduler/trigger
""")


if __name__ == "__main__":
    asyncio.run(main())
