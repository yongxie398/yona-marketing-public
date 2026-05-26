import asyncio
import sys
sys.path.insert(0, '.')

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services.campaign_scheduler import campaign_scheduler
from app.services.enhanced_ai_agent import enhanced_ai_agent_service

async def execute_new():
    with Session(engine) as session:
        # Find the pending campaign with the new context
        result = session.execute(
            text('''SELECT ce.id, ce.decision_id, ce.context_id, ce.store_id, 
                           ce.campaign_type, ce.customer_id
                    FROM campaign_execution ce
                    WHERE ce.status = 'pending'
                    AND ce.store_id = :store_id
                    ORDER BY ce.created_at DESC
                    LIMIT 1'''),
            {'store_id': 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'}
        )
        row = result.fetchone()
        if not row:
            print("No pending campaign found")
            return
        
        execution_id = row[0]
        decision_id = row[1]
        context_id = row[2]
        store_id = row[3]
        campaign_type = row[4]
        customer_id = row[5]
        
        print(f"Found pending campaign: {execution_id}")
        print(f"  Decision ID: {decision_id}")
        print(f"  Context ID: {context_id}")
        print(f"  Campaign Type: {campaign_type}")
        
        # Get context data
        context = await campaign_scheduler._get_context_data(context_id)
        if not context:
            print("No context found!")
            return
        
        print("\nContext Data:")
        customer = context.get('customer', {})
        print(f"  Customer first_name: {customer.get('first_name')}")
        
        store = context.get('store', {})
        print(f"  Store domain: {store.get('domain')}")
        print(f"  Store has access_token: {bool(store.get('access_token'))}")
        
        trigger_event = context.get('trigger_event', {})
        if trigger_event:
            print(f"  Has trigger_event: Yes")
            te_payload = trigger_event.get('payload', {})
            line_items = te_payload.get('line_items', [])
            print(f"  Line items count: {len(line_items)}")
            for item in line_items:
                print(f"    - {item.get('title')}: ${item.get('price')}")
        else:
            print(f"  Has trigger_event: No")
        
        # Execute the campaign
        print("\nExecuting campaign...")
        try:
            result = await enhanced_ai_agent_service.execute_scheduled_campaign(
                decision_id=decision_id,
                store_id=store_id,
                customer_id=customer_id,
                campaign_type=campaign_type,
                context=context
            )
            print(f"Execution result: {result}")
        except Exception as e:
            print(f"Error executing campaign: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(execute_new())
