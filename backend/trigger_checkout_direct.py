"""
Trigger Checkout Abandoned Campaign - Direct Approach

This script directly calls the AI decision engine and then schedules the campaign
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


async def trigger_campaign():
    """Trigger the checkout abandoned campaign directly"""
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    from app.services.ai_decision_engine import AIDecisionEngine, CampaignType
    from app.services.ai_service import AIService
    from app.services.campaign_scheduler import campaign_scheduler
    
    print("=" * 80)
    print("TRIGGERING CHECKOUT ABANDONED CAMPAIGN - DIRECT")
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
    
    # Create checkout_started event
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
    
    # Process through AI decision engine
    print(f"\n🤖 Processing through AI decision engine...")
    decision_engine = AIDecisionEngine(DatabaseService, AIService())
    
    try:
        decision = await decision_engine.process_event(event_record)
        
        if not decision:
            print("❌ No decision returned")
            return
        
        print(f"✅ Decision made:")
        print(f"   Type: {decision.get('decision_type')}")
        print(f"   Campaign: {decision.get('campaign_type')}")
        
        if decision.get('decision_type') != 'send':
            print(f"   Reason: {decision.get('decision_reason')}")
            print("\n⚠️ Campaign was skipped")
            return
        
        # Schedule the campaign
        print(f"\n📅 Scheduling campaign...")
        
        campaign_type = decision.get('campaign_type')
        scheduled_at = decision.get('scheduled_at')
        
        # Build context with all necessary data
        context = {
            "decision": decision,
            "event_id": str(event_record.id),
            "event_type": event_record.event_type,
            "event_payload": payload,
            "customer": customer,
            "scheduled_at": scheduled_at.isoformat() if scheduled_at else None
        }
        
        # Use default delay from campaign_scheduler config (1 hour for checkout_abandonment)
        decision_id = await campaign_scheduler.schedule_campaign(
            store_id=STORE_ID,
            customer_id=CUSTOMER_ID,
            campaign_type=campaign_type,
            context=context,
            custom_delay_minutes=None  # Use configured delay
        )
        
        if decision_id:
            print(f"✅ Campaign scheduled successfully!")
            print(f"   Decision ID: {decision_id}")
            print(f"   Campaign: {campaign_type}")
        else:
            print("❌ Failed to schedule campaign")
            
    except Exception as e:
        print(f"❌ Error: {e}")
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
                SELECT id, decision_type, campaign_type, scheduled_at, decision_reason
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
            if row[4]:
                print(f"   Error: {row[4]}")
        else:
            print("\nNo campaign execution records")


async def main():
    """Main function"""
    await trigger_campaign()
    await check_results()
    
    print("\n" + "=" * 80)
    print("DONE")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
