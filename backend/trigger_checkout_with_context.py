"""
Trigger Checkout Abandoned Campaign with Full Context

This script creates a proper checkout_started event with full context
to trigger the cart_abandonment campaign correctly.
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


async def create_proper_checkout_event():
    """Create a proper checkout_started event with full context"""
    from app.models.event import EventCreateInternal
    from app.services.database_service import DatabaseService
    
    print("=" * 80)
    print("CREATING CHECKOUT EVENT WITH FULL CONTEXT")
    print("=" * 80)
    
    # Create event with timestamp 2 hours ago (to bypass 1-hour inactivity rule)
    occurred_at = datetime.now(timezone.utc) - timedelta(hours=2)
    
    # Full checkout payload with all required fields
    payload = {
        "customer": {
            "id": CUSTOMER_ID,
            "email": "yongxie398@gmail.com",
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
                "image": "https://cdn.shopify.com/s/files/1/1234/products/yoga-mat.jpg"
            },
            {
                "id": "line_item_2",
                "product_id": "prod_456",
                "variant_id": "var_456",
                "title": "Resistance Bands Set",
                "variant_title": "Heavy",
                "quantity": 2,
                "price": "24.99",
                "image": "https://cdn.shopify.com/s/files/1/1234/products/bands.jpg"
            }
        ],
        "subtotal_price": "109.97",
        "total_price": "119.97",
        "currency": "USD",
        "abandoned_checkout_url": f"https://yona-prod.myshopify.com/checkouts/{uuid4()}",
        "checkout_id": str(uuid4()),
        "cart_value": 119.97  # Important: cart value > $10
    }
    
    event_data = EventCreateInternal(
        store_id=UUID(STORE_ID),
        customer_id=UUID(CUSTOMER_ID),
        event_type="checkout_started",
        occurred_at=occurred_at,
        payload=payload
    )
    
    event_record = await DatabaseService.create_event(event_data)
    print(f"✅ Event created: {event_record.id}")
    print(f"   Type: {event_record.event_type}")
    print(f"   Occurred at: {event_record.occurred_at}")
    
    return event_record


async def trigger_with_enhanced_agent(event_record):
    """Use the enhanced AI agent to process the event"""
    from app.services.enhanced_ai_agent import EnhancedAIAgentService
    from app.services.database_service import DatabaseService
    from app.services.ai_service import ai_service
    
    print("\n" + "=" * 80)
    print("PROCESSING WITH ENHANCED AI AGENT")
    print("=" * 80)
    
    service = EnhancedAIAgentService(DatabaseService, ai_service)
    
    try:
        result = await service.process_event(event_record)
        if result:
            print(f"✅ Campaign processed successfully!")
            print(f"   Decision ID: {result.get('decision_id')}")
            print(f"   Message ID: {result.get('message_id')}")
            print(f"   Status: {result.get('status')}")
        else:
            print("⚠️  No result returned from enhanced AI agent")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()


async def check_results():
    """Check the results"""
    print("\n" + "=" * 80)
    print("CHECKING RESULTS")
    print("=" * 80)
    
    with Session(engine) as session:
        # Check messages
        result = session.execute(
            text("""
                SELECT id, status, sent_at, created_at
                FROM messages
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                ORDER BY created_at DESC
                LIMIT 3
            """),
            {"store_id": STORE_ID, "customer_id": CUSTOMER_ID}
        )
        rows = result.fetchall()
        if rows:
            print("\n📧 Messages:")
            for row in rows:
                print(f"   ID: {row[0]}")
                print(f"   Status: {row[1]}")
                print(f"   Sent At: {row[2]}")
                print(f"   Created: {row[3]}")
