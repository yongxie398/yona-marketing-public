"""
Test Checkout Abandoned Campaign for Store: c0bd2655-f86e-4441-bf59-a7080e72f3e5

This script triggers a checkout abandoned campaign test by:
1. Finding or creating a test customer for the store
2. Simulating a checkout_started event
3. Checking if the AI decision engine triggers a cart_abandonment campaign
4. Investigating why the email might not be visible

Usage:
    cd yona-marketing/backend
    python test_checkout_abandoned_campaign.py
"""

import asyncio
import sys
import os
import json
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine, SessionLocal
from sqlalchemy import text
from sqlalchemy.orm import Session

# Store ID provided by user
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


async def get_store_info(store_id: str):
    """Get store information from database"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, name, domain, brand_tone, access_token, status, platform_store_id
                FROM stores
                WHERE id = :store_id
            """),
            {"store_id": store_id}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "name": row[1],
                "domain": row[2],
                "brand_tone": row[3],
                "has_access_token": bool(row[4]),
                "status": row[5],
                "platform_store_id": row[6]
            }
        return None


async def get_or_create_test_customer(store_id: str):
    """Get an existing customer or create a test customer for the store"""
    with Session(engine) as session:
        # First try to find an existing customer with email
        result = session.execute(
            text("""
                SELECT id, email, first_name, last_name, external_customer_id, email_opt_in
                FROM customers
                WHERE store_id = :store_id
                AND email IS NOT NULL
                AND email != ''
                ORDER BY created_at DESC
                LIMIT 1
            """),
            {"store_id": store_id}
        )
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": row[1],
                "first_name": row[2] or "Test",
                "last_name": row[3] or "Customer",
                "external_customer_id": row[4],
                "email_opt_in": row[5] if row[5] is not None else True
            }
        
        # Create a test customer
        customer_id = uuid4()
        result = session.execute(
            text("""
                INSERT INTO customers (
                    id, store_id, email, first_name, last_name, 
                    email_opt_in, sms_opt_in, created_at, updated_at
                )
                VALUES (
                    :id, :store_id, :email, :first_name, :last_name,
                    :email_opt_in, :sms_opt_in, NOW(), NOW()
                )
                RETURNING id
            """),
            {
                "id": str(customer_id),
                "store_id": store_id,
                "email": f"test_{datetime.now().strftime('%Y%m%d%H%M%S')}@example.com",
                "first_name": "Test",
                "last_name": "Customer",
                "email_opt_in": True,
                "sms_opt_in": False
            }
        )
        session.commit()
        row = result.fetchone()
        if row:
            return {
                "id": str(row[0]),
                "email": f"test_{datetime.now().strftime('%Y%m%d%H%M%S')}@example.com",
                "first_name": "Test",
                "last_name": "Customer",
                "external_customer_id": None,
                "email_opt_in": True
            }
        return None


async def create_checkout_started_event(store_id: str, customer_id: str):
    """Create a checkout_started event to trigger cart abandonment"""
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    
    event_id = uuid4()
    occurred_at = datetime.now(timezone.utc) - timedelta(hours=2)  # 2 hours ago to bypass the 1-hour delay rule
    
    # Create a realistic checkout payload
    payload = {
        "customer": {
            "id": customer_id,
            "email": "test@example.com",
            "first_name": "Test",
            "last_name": "Customer"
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
        "abandoned_checkout_url": f"https://example-store.myshopify.com/checkouts/{uuid4()}",
        "checkout_id": str(uuid4())
    }
    
    event_data = EventCreateInternal(
        store_id=UUID(store_id),
        customer_id=UUID(customer_id),
        event_type="checkout_started",
        occurred_at=occurred_at,
        payload=payload
    )
    
    event_record = await DatabaseService.create_event(event_data)
    return event_record


async def trigger_decision_engine(event_record):
    """Trigger the AI decision engine for the event"""
    from app.services.ai_decision_engine import AIDecisionEngine, CampaignType
    from app.services.database_service import DatabaseService
    from app.services.ai_service import AIService
    
    decision_engine = AIDecisionEngine(DatabaseService, AIService())
    decision = await decision_engine.process_event(event_record)
    return decision


async def check_recent_ai_decisions(store_id: str, customer_id: str):
    """Check recent AI decisions for this customer"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, decision_type, campaign_type, decision_reason, scheduled_at, created_at
                FROM ai_decisions
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"store_id": store_id, "customer_id": customer_id}
        )
        decisions = []
        for row in result.fetchall():
            decisions.append({
                "id": str(row[0]),
                "decision_type": row[1],
                "campaign_type": row[2],
                "decision_reason": row[3],
                "scheduled_at": row[4],
                "created_at": row[5]
            })
        return decisions


async def check_scheduled_messages(store_id: str, customer_id: str):
    """Check if there are any scheduled messages"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, decision_id, subject, status, sent_at, scheduled_at, created_at
                FROM messages
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"store_id": store_id, "customer_id": customer_id}
        )
        messages = []
        for row in result.fetchall():
            messages.append({
                "id": str(row[0]),
                "decision_id": str(row[1]) if row[1] else None,
                "subject": row[2],
                "status": row[3],
                "sent_at": row[4],
                "scheduled_at": row[5],
                "created_at": row[6]
            })
        return messages


async def check_campaign_deduplication(store_id: str, customer_id: str):
    """Check campaign deduplication records"""
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT id, event_type, campaign_type, triggered_at, status
                FROM campaign_triggers
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY triggered_at DESC
                LIMIT 5
            """),
            {"store_id": store_id, "customer_id": customer_id}
        )
        triggers = []
        for row in result.fetchall():
            triggers.append({
                "id": str(row[0]),
                "event_type": row[1],
                "campaign_type": row[2],
                "triggered_at": row[3],
                "status": row[4]
            })
        return triggers


async def check_fatigue_limits(store_id: str, customer_id: str):
    """Check customer fatigue data"""
    with Session(engine) as session:
        # Count messages in last 24 hours
        result_24h = session.execute(
            text("""
                SELECT COUNT(*) as count
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '24 hours'
            """),
            {"customer_id": customer_id, "store_id": store_id}
        )
        messages_24h = result_24h.fetchone()[0]
        
        # Count messages in last 7 days
        result_7d = session.execute(
            text("""
                SELECT COUNT(*) as count
                FROM messages
                WHERE customer_id = :customer_id
                AND store_id = :store_id
                AND sent_at >= NOW() - INTERVAL '7 days'
            """),
            {"customer_id": customer_id, "store_id": store_id}
        )
        messages_7d = result_7d.fetchone()[0]
        
        return {
            "messages_24h": messages_24h,
            "messages_7d": messages_7d
        }


async def main():
    """Main test function"""
    print("=" * 80)
    print("CHECKOUT ABANDONED CAMPAIGN TEST")
    print(f"Store ID: {STORE_ID}")
    print("=" * 80)
    
    # 1. Get store info
    print("\n[Step 1] Getting store information...")
    store = await get_store_info(STORE_ID)
    if not store:
        print(f"❌ Store not found: {STORE_ID}")
        return
    
    print(f"✅ Store found:")
    print(f"   Name: {store['name']}")
    print(f"   Domain: {store['domain']}")
    print(f"   Brand Tone: {store['brand_tone']}")
    print(f"   Status: {store['status']}")
    print(f"   Has Access Token: {store['has_access_token']}")
    
    if store['status'] != 'active':
        print(f"\n⚠️  Warning: Store status is '{store['status']}', not 'active'")
        print("   This may prevent campaigns from being sent.")
    
    # 2. Get or create test customer
    print("\n[Step 2] Getting test customer...")
    customer = await get_or_create_test_customer(STORE_ID)
    if not customer:
        print("❌ Failed to get or create test customer")
        return
    
    print(f"✅ Customer:")
    print(f"   ID: {customer['id']}")
    print(f"   Email: {customer['email']}")
    print(f"   Name: {customer['first_name']} {customer['last_name']}")
    print(f"   Email Opt-in: {customer['email_opt_in']}")
    
    if not customer['email_opt_in']:
        print(f"\n⚠️  Warning: Customer has not opted in to marketing emails")
        print("   This will prevent campaigns from being sent.")
    
    # 3. Check fatigue limits
    print("\n[Step 3] Checking fatigue limits...")
    fatigue = await check_fatigue_limits(STORE_ID, customer['id'])
    print(f"   Messages in last 24h: {fatigue['messages_24h']}")
    print(f"   Messages in last 7 days: {fatigue['messages_7d']}")
    
    if fatigue['messages_24h'] >= 1:
        print(f"\n⚠️  Warning: Daily fatigue limit reached (1 message per day)")
        print("   This may prevent the campaign from being sent.")
    
    # 4. Create checkout_started event
    print("\n[Step 4] Creating checkout_started event...")
    try:
        event_record = await create_checkout_started_event(STORE_ID, customer['id'])
        print(f"✅ Event created:")
        print(f"   Event ID: {event_record.id}")
        print(f"   Event Type: {event_record.event_type}")
        print(f"   Occurred At: {event_record.occurred_at}")
    except Exception as e:
        print(f"❌ Failed to create event: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 5. Trigger decision engine
    print("\n[Step 5] Triggering AI decision engine...")
    try:
        decision = await trigger_decision_engine(event_record)
        if decision:
            print(f"✅ Decision made:")
            print(f"   Decision Type: {decision.get('decision_type')}")
            print(f"   Campaign Type: {decision.get('campaign_type')}")
            print(f"   Reason: {decision.get('decision_reason')}")
            print(f"   Scheduled At: {decision.get('scheduled_at')}")
        else:
            print("⚠️  Decision engine returned None (no decision made)")
    except Exception as e:
        print(f"❌ Error in decision engine: {e}")
        import traceback
        traceback.print_exc()
    
    # 6. Check AI decisions
    print("\n[Step 6] Checking recent AI decisions...")
    decisions = await check_recent_ai_decisions(STORE_ID, customer['id'])
    if decisions:
        print(f"✅ Found {len(decisions)} recent decisions:")
        for d in decisions:
            print(f"\n   Decision ID: {d['id']}")
            print(f"   Type: {d['decision_type']}")
            print(f"   Campaign: {d['campaign_type']}")
            print(f"   Reason: {d['decision_reason'][:100]}..." if d['decision_reason'] and len(d['decision_reason']) > 100 else f"   Reason: {d['decision_reason']}")
            print(f"   Scheduled At: {d['scheduled_at']}")
            print(f"   Created At: {d['created_at']}")
    else:
        print("⚠️  No AI decisions found")
    
    # 7. Check scheduled messages
    print("\n[Step 7] Checking scheduled messages...")
    messages = await check_scheduled_messages(STORE_ID, customer['id'])
    if messages:
        print(f"✅ Found {len(messages)} messages:")
        for m in messages:
            print(f"\n   Message ID: {m['id']}")
            print(f"   Subject: {m['subject']}")
            print(f"   Status: {m['status']}")
            print(f"   Sent At: {m['sent_at']}")
            print(f"   Scheduled At: {m['scheduled_at']}")
    else:
        print("⚠️  No messages found")
    
    # 8. Check campaign deduplication
    print("\n[Step 8] Checking campaign deduplication records...")
    triggers = await check_campaign_deduplication(STORE_ID, customer['id'])
    if triggers:
        print(f"✅ Found {len(triggers)} campaign triggers:")
        for t in triggers:
            print(f"\n   Trigger ID: {t['id']}")
            print(f"   Event Type: {t['event_type']}")
            print(f"   Campaign Type: {t['campaign_type']}")
            print(f"   Triggered At: {t['triggered_at']}")
            print(f"   Status: {t['status']}")
    else:
        print("ℹ️  No campaign triggers found")
    
    # 9. Summary and diagnosis
    print("\n" + "=" * 80)
    print("DIAGNOSIS SUMMARY")
    print("=" * 80)
    
    issues = []
    
    if store['status'] != 'active':
        issues.append(f"Store status is '{store['status']}', not 'active'")
    
    if not customer['email_opt_in']:
        issues.append("Customer has not opted in to marketing emails")
    
    if fatigue['messages_24h'] >= 1:
        issues.append("Daily fatigue limit reached (1 message per 24h)")
    
    if not decisions:
        issues.append("No AI decisions were created - decision engine may have skipped")
    else:
        latest_decision = decisions[0]
        if latest_decision['decision_type'] == 'skip':
            issues.append(f"Latest decision was SKIP: {latest_decision['decision_reason']}")
    
    if not messages:
        issues.append("No messages were created")
    else:
        latest_message = messages[0]
        if latest_message['status'] != 'sent' and not latest_message['scheduled_at']:
            issues.append(f"Message status is '{latest_message['status']}', not scheduled or sent")
    
    if issues:
        print("\n⚠️  ISSUES FOUND:")
        for issue in issues:
            print(f"   - {issue}")
    else:
        print("\n✅ No issues found - campaign should be working!")
    
    print("\n" + "=" * 80)
    print("RECOMMENDATIONS")
    print("=" * 80)
    
    if not decisions or (decisions and decisions[0]['decision_type'] == 'skip'):
        print("""
1. The AI decision engine may have skipped the campaign due to:
   - Control group assignment (10% of customers are in control group)
   - Campaign deduplication (cooldown period between campaigns)
   - Business rules (cart value < $10, recent purchase, etc.)
   
2. To see the exact reason, check the decision_reason field above.

3. You can manually schedule a campaign using the scheduler API:
   POST /api/v1/scheduler/schedule/cart_abandonment
   {
       "store_id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
       "customer_id": "<customer_id>",
       "custom_delay_minutes": 0
   }
""")
    
    if not messages:
        print("""
4. No messages were created. This could be because:
   - The AI decision engine skipped the campaign
   - The message creation failed
   - The campaign is still pending in the scheduler
   
5. Check the scheduler status:
   GET /api/v1/scheduler/scheduled
""")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
