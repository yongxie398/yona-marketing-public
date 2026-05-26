"""
Test Context Assembler

This script triggers a checkout event through the normal event processing flow
to see the ContextAssembler logs and understand how customer data is processed.
"""

import asyncio
import sys
import os
from datetime import datetime, timezone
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


async def test_with_context_assembler():
    """Test using the normal event processing flow with ContextAssembler"""
    from app.services.event_processor import EventProcessor
    from app.services.database_service import DatabaseService
    from app.models.event import EventCreateInternal
    
    print("=" * 80)
    print("TESTING WITH CONTEXT ASSEMBLER (Normal Flow)")
    print("=" * 80)
    
    # Clear existing triggers
    await clear_existing_triggers()
    
    # Create a checkout_started event with real customer data
    print(f"\n📝 Creating checkout_started event...")
    
    # Simulate Shopify webhook payload with real customer data
    event_data = {
        'id': str(uuid4()),
        'verb': 'checkout_started',
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'customer': {
            'id': 10230848192800,
            'email': 'yongxie398@gmail.com',
            'first_name': 'steven',
            'last_name': 'xie',
            'accepts_marketing': True
        },
        'line_items': [
            {
                'id': 'line_item_1',
                'product_id': 'prod_123',
                'variant_id': 'var_123',
                'title': 'Premium Yoga Mat',
                'quantity': 1,
                'price': '59.99'
            },
            {
                'id': 'line_item_2',
                'product_id': 'prod_456',
                'variant_id': 'var_456',
                'title': 'Resistance Bands Set',
                'quantity': 2,
                'price': '24.99'
            }
        ],
        'subtotal_price': '109.97',
        'total_price': '119.97',
        'currency': 'USD',
        'abandoned_checkout_url': f'https://yona-prod.myshopify.com/checkouts/{uuid4()}',
        'checkout_id': str(uuid4())
    }
    
    # Process the event through EventProcessor (uses ContextAssembler)
    print(f"\n🔄 Processing event through EventProcessor...")
    event_processor = EventProcessor(DatabaseService())
    
    result = await event_processor.process_event(event_data, STORE_ID)
    
    print(f"\n📊 Event Processing Result:")
    print(f"   Result: {result}")
    
    if result.get('success'):
        event_id = result.get('event_id')
        print(f"   Event ID: {event_id}")
        
        # Check if campaign was triggered
        print(f"\n🔍 Checking if campaign was triggered...")
        with Session(engine) as session:
            result = session.execute(text("""
                SELECT id, campaign_type, status, scheduled_at
                FROM campaign_execution
                WHERE store_id = :store_id
                AND customer_id = :customer_id
                AND status = 'pending'
                ORDER BY created_at DESC
                LIMIT 1
            """), {"store_id": STORE_ID, "customer_id": CUSTOMER_ID})
            row = result.fetchone()
            if row:
                print(f"   ✅ Campaign triggered:")
                print(f"      ID: {row[0]}")
                print(f"      Type: {row[1]}")
                print(f"      Status: {row[2]}")
                print(f"      Scheduled At: {row[3]}")
            else:
                print(f"   ⚠️ No pending campaign found")
    
    print("\n" + "=" * 80)
    print("TEST COMPLETED - Check logs above for ContextAssembler output")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_with_context_assembler())
