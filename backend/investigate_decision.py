"""
Script to investigate a specific decision_id and retrieve ai_contexts data
"""

import asyncio
import sys
import json
from uuid import UUID

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def investigate_decision(decision_id: str):
    """Investigate a specific decision and its ai_contexts"""
    
    print("=" * 80)
    print(f"Investigating Decision ID: {decision_id}")
    print("=" * 80)
    
    with Session(engine) as session:
        # 1. Get the ai_decision record
        print("\n[1] AI Decision Record:")
        result = session.execute(
            text("""
                SELECT id, store_id, context_id, decision_type, campaign_type, 
                       decision_reason, created_at, scheduled_at
                FROM ai_decisions
                WHERE id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        row = result.fetchone()
        
        if not row:
            print("  ❌ Decision not found!")
            return
        
        store_id = row[1]
        context_id = row[2]
        campaign_type = row[4]
        
        print(f"  Decision ID: {row[0]}")
        print(f"  Store ID: {store_id}")
        print(f"  Context ID: {context_id}")
        print(f"  Decision Type: {row[3]}")
        print(f"  Campaign Type: {campaign_type}")
        print(f"  Decision Reason: {row[5]}")
        print(f"  Created At: {row[6]}")
        print(f"  Scheduled At: {row[7]}")
        
        # 2. Get the ai_context for this decision
        print("\n[2] AI Context for this decision:")
        order_data = None
        store_domain = None
        has_access_token = False
        
        if context_id:
            result = session.execute(
                text("""
                    SELECT id, store_id, customer_id, trigger_event_id, context_payload, created_at
                    FROM ai_contexts
                    WHERE id = :context_id
                """),
                {"context_id": str(context_id)}
            )
            ctx_row = result.fetchone()
            
            if ctx_row:
                print(f"  Context ID: {ctx_row[0]}")
                print(f"  Store ID: {ctx_row[1]}")
                print(f"  Customer ID: {ctx_row[2]}")
                print(f"  Trigger Event ID: {ctx_row[3]}")
                print(f"  Created At: {ctx_row[5]}")
                
                customer_id = ctx_row[2]
                trigger_event_id = ctx_row[3]
                
                # Parse context_payload
                context_payload = ctx_row[4]
                if isinstance(context_payload, str):
                    try:
                        context_payload = json.loads(context_payload)
                    except:
                        pass
                
                if isinstance(context_payload, dict):
                    print(f"\n  Context Payload Keys: {list(context_payload.keys())}")
                    
                    # Check for store data first
                    if 'store' in context_payload:
                        store = context_payload['store']
                        print(f"\n  [Store in ai_context]:")
                        if isinstance(store, dict):
                            store_domain = store.get('domain')
                            has_access_token = bool(store.get('access_token'))
                            print(f"    Domain: {store_domain}")
                            print(f"    Has Access Token: {has_access_token}")
                            print(f"    Platform Store ID: {store.get('platform_store_id') or store.get('shopify_shop_id')}")
                    
                    # Check for trigger_event
                    if 'trigger_event' in context_payload:
                        trigger_event = context_payload['trigger_event']
                        print(f"\n  [Trigger Event in ai_context]:")
                        if isinstance(trigger_event, dict):
                            print(f"    Event ID: {trigger_event.get('id')}")
                            print(f"    Event Type: {trigger_event.get('event_type')}")
                            payload = trigger_event.get('payload', {})
                            if isinstance(payload, dict):
                                print(f"    Payload Keys: {list(payload.keys())}")
                                # Check for nested order
                                if 'order' in payload:
                                    nested_order = payload['order']
                                    print(f"\n    [Nested Order in payload]:")
                                    if isinstance(nested_order, dict):
                                        order_data = nested_order
                                        print(f"      Order Keys: {list(nested_order.keys())}")
                                        print(f"      Order ID: {nested_order.get('id')}")
                                        print(f"      Order Number: {nested_order.get('name') or nested_order.get('order_number')}")
                                        line_items = nested_order.get('line_items', [])
                                        print(f"      Line Items Count: {len(line_items)}")
                                        for k, item in enumerate(line_items[:5]):
                                            print(f"        Item {k+1}: {item.get('title')} (product_id: {item.get('product_id')}, variant_id: {item.get('variant_id')})")
                else:
                    print(f"  Context Payload (raw): {context_payload[:500] if isinstance(context_payload, str) else 'N/A'}")
            else:
                print("  ❌ AI Context not found!")
        else:
            print("  ❌ No context_id in decision!")
        
        # 3. Get the ai_generation record for content
        print("\n[3] AI Generation Record:")
        result = session.execute(
            text("""
                SELECT id, decision_id, model, prompt, generated_subject, generated_body, latency_ms, created_at
                FROM ai_generations
                WHERE decision_id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        gen_row = result.fetchone()
        
        if gen_row:
            print(f"  Generation ID: {gen_row[0]}")
            print(f"  Model: {gen_row[2]}")
            print(f"  Subject: {gen_row[4]}")
            print(f"  Latency: {gen_row[6]}ms")
            print(f"  Created At: {gen_row[7]}")
            
            # Check body for recommendations
            body = gen_row[5] or ""
            if "recommendations_section_html" in body:
                print(f"  Contains recommendations_section_html: Yes")
            if "Explore More" in body:
                print(f"  Contains fallback 'Explore More': Yes (recommendations failed)")
            if "product_images_section" in body:
                print(f"  Contains product_images_section: Yes")
        else:
            print("  ❌ No ai_generation record found!")
        
        # 4. Get the message that was sent
        print("\n[4] Message Sent:")
        result = session.execute(
            text("""
                SELECT id, decision_id, channel, status, sent_at, created_at
                FROM messages
                WHERE decision_id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        msg_row = result.fetchone()
        
        if msg_row:
            print(f"  Message ID: {msg_row[0]}")
            print(f"  Channel: {msg_row[2]}")
            print(f"  Status: {msg_row[3]}")
            print(f"  Sent At: {msg_row[4]}")
        else:
            print("  ❌ No message found for this decision!")
        
        # 5. Check campaign_execution record
        print("\n[5] Campaign Execution Record:")
        result = session.execute(
            text("""
                SELECT id, decision_id, campaign_type, status, executed_at, error_message
                FROM campaign_execution
                WHERE decision_id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        exec_row = result.fetchone()
        
        if exec_row:
            print(f"  Execution ID: {exec_row[0]}")
            print(f"  Campaign Type: {exec_row[2]}")
            print(f"  Status: {exec_row[3]}")
            print(f"  Executed At: {exec_row[4]}")
            if exec_row[5]:
                print(f"  Error Message: {exec_row[5]}")
        else:
            print("  ℹ️ No campaign_execution record found")
        
        # 6. Test recommendation service if we have order data
        if order_data and store_domain and has_access_token:
            print("\n[6] Testing Recommendation Service:")
            line_items = order_data.get('line_items', [])
            if line_items:
                first_item = line_items[0]
                product_id = first_item.get('product_id')
                purchased_product_ids = [item.get('product_id') for item in line_items if item.get('product_id')]
                
                print(f"  First Product ID: {product_id}")
                print(f"  All Purchased Product IDs: {purchased_product_ids}")
                print(f"  Store Domain: {store_domain}")
                
                # Try to get recommendations
                try:
                    from app.services.recommendation_service import recommendation_service
                    
                    # Get store access token from database
                    result = session.execute(
                        text("SELECT access_token FROM stores WHERE id = :store_id"),
                        {"store_id": str(store_id)}
                    )
                    store_row = result.fetchone()
                    access_token = store_row[0] if store_row else None
                    
                    if access_token and product_id:
                        print(f"  Fetching recommendations...")
                        recs = await recommendation_service.get_recommendations(
                            store_domain=store_domain,
                            access_token=access_token,
                            product_id=product_id,
                            purchased_product_ids=purchased_product_ids
                        )
                        print(f"  Recommendations returned: {len(recs)}")
                        for i, rec in enumerate(recs[:3]):
                            print(f"    Rec {i+1}: {rec.title} (${rec.price}) - {rec.handle}")
                    else:
                        print(f"  ⚠️ Missing access_token or product_id")
                        print(f"    Access Token: {'Yes' if access_token else 'No'}")
                        print(f"    Product ID: {product_id}")
                except Exception as e:
                    print(f"  ❌ Error fetching recommendations: {e}")
                    import traceback
                    traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("Investigation Complete")
    print("=" * 80)

if __name__ == "__main__":
    decision_id = "b7e469af-7b94-4563-851f-e5d816c47cc2"
    asyncio.run(investigate_decision(decision_id))
