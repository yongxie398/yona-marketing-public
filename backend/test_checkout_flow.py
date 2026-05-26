"""
Test Checkout Abandoned Campaign Flow

This script tests the complete flow including:
1. Clearing existing triggers (for clean test)
2. Creating checkout_started event
3. Processing through AI decision engine
4. Verifying campaign is scheduled with 1-hour delay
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


async def clear_existing_triggers():
    """Clear existing campaign triggers for clean test"""
    print("\n🧹 Clearing existing triggers...")
    with Session(engine) as session:
        # Clear fatigue_state
        session.execute(text("""
            DELETE FROM fatigue_state 
            WHERE customer_id = :customer_id AND store_id = :store_id
        """), {"customer_id": CUSTOMER_ID, "store_id": STORE_ID})
        
        # Clear campaign_triggers
        session.execute(text("""
            DELETE FROM campaign_triggers 
            WHERE customer_id = :customer_id AND store_id = :store_id
        """), {"customer_id": CUSTOMER_ID, "store_id": STORE_ID})
        
        # Clear pending campaign_executions
        session.execute(text("""
            DELETE FROM campaign_execution 
            WHERE customer_id = :customer_id 
            AND store_id = :store_id 
            AND status = 'pending'
        """), {"customer_id": CUSTOMER_ID, "store_id": STORE_ID})
        
        session.commit()
        print("✅ Existing triggers cleared")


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


async def test_checkout_flow():
    """Test the complete checkout abandoned flow"""
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    from app.services.ai_decision_engine import AIDecisionEngine, CampaignType
    from app.services.ai_service import AIService
    from app.services.campaign_scheduler import campaign_scheduler
    
    print("=" * 80)
    print("TESTING CHECKOUT ABANDONED CAMPAIGN FLOW")
    print("=" * 80)
    
    # Step 1: Clear existing triggers
    await clear_existing_triggers()
    
    # Step 2: Get customer info
    customer = await get_customer_info(CUSTOMER_ID, STORE_ID)
    if not customer:
        print(f"❌ Customer not found: {CUSTOMER_ID}")
        return
    
    print(f"\n👤 Customer Info:")
    print(f"   ID: {customer['id']}")
    print(f"   Email: {customer['email']}")
    print(f"   Email Opt-in: {customer['email_opt_in']}")
    
    # Step 3: Create checkout_started event
    print(f"\n📝 Step 1: Creating checkout_started event...")
    occurred_at = datetime.now(timezone.utc)
    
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
                "quantity": 1,
                "price": "59.99"
            },
            {
                "id": "line_item_2",
                "product_id": "prod_456",
                "variant_id": "var_456",
                "title": "Resistance Bands Set",
                "quantity": 2,
                "price": "24.99"
            }
        ],
        "subtotal_price": "109.97",
        "total_price": "119.97",
        "currency": "USD",
        "abandoned_checkout_url": f"https://yona-prod.myshopify.com/checkouts/{uuid4()}",
        "checkout_id": str(uuid4())
    }
    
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
    
    # Step 4: Process through AI decision engine
    print(f"\n🤖 Step 2: Processing through AI decision engine...")
    decision_engine = AIDecisionEngine(DatabaseService, AIService())
    
    try:
        decision = await decision_engine.process_event(event_record)
        
        if not decision:
            print("❌ No decision returned")
            return
        
        print(f"✅ Decision made:")
        print(f"   Type: {decision.get('decision_type')}")
        print(f"   Campaign: {decision.get('campaign_type')}")
        print(f"   Reason: {decision.get('decision_reason')}")
        
        if decision.get('decision_type') != 'send':
            print("\n⚠️ Campaign was skipped - check logs above for rule failures")
            return
        
    except Exception as e:
        print(f"❌ Error in decision engine: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Step 5: Schedule the campaign
    print(f"\n📅 Step 3: Scheduling campaign...")
    
    campaign_type = decision.get('campaign_type')
    scheduled_at = decision.get('scheduled_at')
    
    context = {
        "decision": decision,
        "event_id": str(event_record.id),
        "event_type": event_record.event_type,
        "event_payload": payload,
        "customer": customer,
        "store": {
            "id": STORE_ID,
            "brand_tone": "professional",
            "name": "Yona Test Store",
            "domain": "yona-prod.myshopify.com",
            "tenant_id": 1  # Default tenant ID for testing
        },
        "scheduled_at": scheduled_at.isoformat() if scheduled_at else None
    }
    
    try:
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
            print(f"   Campaign Type: {campaign_type}")
        else:
            print("❌ Failed to schedule campaign")
            return
            
    except Exception as e:
        print(f"❌ Error scheduling campaign: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Step 6: Verify the scheduled time
    print(f"\n🔍 Step 4: Verifying scheduled time...")
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, campaign_type, scheduled_at, status
                FROM campaign_execution
                WHERE decision_id = :decision_id
            """),
            {"decision_id": decision_id}
        )
        row = result.fetchone()
        if row:
            scheduled_time = row[2]
            now = datetime.now(timezone.utc)
            delay = scheduled_time - now
            print(f"✅ Campaign execution record:")
            print(f"   ID: {row[0]}")
            print(f"   Type: {row[1]}")
            print(f"   Scheduled At: {scheduled_time}")
            print(f"   Status: {row[3]}")
            print(f"   Delay from now: {delay}")
            
            # Verify delay is approximately 1 hour
            expected_delay = timedelta(hours=1)
            tolerance = timedelta(minutes=5)  # Allow 5 minutes tolerance
            
            if abs(delay - expected_delay) < tolerance:
                print(f"\n✅ SUCCESS: Delay is approximately 1 hour as expected!")
            else:
                print(f"\n⚠️ WARNING: Delay is {delay}, expected ~1 hour")
        else:
            print("❌ No campaign execution record found")
    
    print("\n" + "=" * 80)
    print("TEST COMPLETED")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_checkout_flow())
