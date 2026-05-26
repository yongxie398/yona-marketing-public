"""
Test script to verify recommendation service with actual order data
"""

import asyncio
import sys
import json

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.recommendation_service import recommendation_service

async def test_recommendations():
    """Test recommendation service with actual order data"""
    
    decision_id = "b7e469af-7b94-4563-851f-e5d816c47cc2"
    
    print("=" * 80)
    print(f"Testing Recommendations for Decision: {decision_id}")
    print("=" * 80)
    
    with Session(engine) as session:
        # Get the ai_context for this decision
        result = session.execute(
            text("""
                SELECT c.context_payload, c.store_id
                FROM ai_contexts c
                JOIN ai_decisions d ON d.context_id = c.id
                WHERE d.id = :decision_id
            """),
            {"decision_id": str(decision_id)}
        )
        row = result.fetchone()
        
        if not row:
            print("❌ No context found!")
            return
        
        context_payload = row[0]
        store_id = row[1]
        
        if isinstance(context_payload, str):
            try:
                context_payload = json.loads(context_payload)
            except:
                pass
        
        # Get order data from trigger_event payload
        trigger_event = context_payload.get('trigger_event', {})
        payload = trigger_event.get('payload', {})
        order_data = payload.get('order', payload)  # Order might be nested or directly in payload
        
        print("\n[1] Order Data:")
        print(f"  Order ID: {order_data.get('id')}")
        print(f"  Order Number: {order_data.get('name') or order_data.get('order_number')}")
        
        line_items = order_data.get('line_items', [])
        print(f"  Line Items Count: {len(line_items)}")
        
        for i, item in enumerate(line_items):
            print(f"    Item {i+1}: {item.get('title')} (product_id: {item.get('product_id')}, variant_id: {item.get('variant_id')})")
        
        # Get store credentials
        result = session.execute(
            text("SELECT domain, access_token FROM stores WHERE id = :store_id"),
            {"store_id": str(store_id)}
        )
        store_row = result.fetchone()
        
        if not store_row:
            print("\n❌ Store not found!")
            return
        
        store_domain = store_row[0]
        access_token = store_row[1]
        
        print(f"\n[2] Store Configuration:")
        print(f"  Domain: {store_domain}")
        print(f"  Has Access Token: {bool(access_token)}")
        
        # Test recommendation service
        if line_items and access_token:
            first_item = line_items[0]
            product_id = first_item.get('product_id')
            purchased_product_ids = [item.get('product_id') for item in line_items if item.get('product_id')]
            
            print(f"\n[3] Testing Recommendation Service:")
            print(f"  First Product ID: {product_id}")
            print(f"  Purchased Product IDs: {purchased_product_ids}")
            
            try:
                # Step 1: Get collection for product
                print(f"\n  Step 1: Getting collection for product {product_id}...")
                collection_id = await recommendation_service._get_collection_id_for_product(
                    store_domain, access_token, product_id
                )
                print(f"  Collection ID: {collection_id}")
                
                if not collection_id:
                    print("  ⚠️ No collection found for this product!")
                    print("  This is why recommendations are not showing - the purchased product is not in any collection.")
                    return
                
                # Step 2: Get products from collection
                print(f"\n  Step 2: Getting products from collection {collection_id}...")
                products = await recommendation_service._get_products_from_collection(
                    store_domain, access_token, collection_id
                )
                print(f"  Products in collection: {len(products)}")
                
                if products:
                    print("\n  Products in collection:")
                    for i, p in enumerate(products[:5]):
                        print(f"    {i+1}. {p.get('title')} (ID: {p.get('id')})")
                
                # Step 3: Filter out purchased
                print(f"\n  Step 3: Filtering out purchased products...")
                filtered = recommendation_service._filter_products(products, purchased_product_ids)
                print(f"  Products after filtering: {len(filtered)}")
                
                if len(filtered) < 2:
                    print(f"  ⚠️ Not enough products after filtering (need at least 2, got {len(filtered)})")
                    print("  This is why the fallback 'Explore More' buttons are shown instead of products.")
                
                # Step 4: Get final recommendations
                print(f"\n  Step 4: Getting final recommendations...")
                recs = await recommendation_service.get_recommendations(
                    store_domain=store_domain,
                    access_token=access_token,
                    product_id=product_id,
                    purchased_product_ids=purchased_product_ids
                )
                
                print(f"\n  Final Recommendations: {len(recs)}")
                for i, rec in enumerate(recs):
                    print(f"    {i+1}. {rec.title} (${rec.price}) - {rec.handle}")
                
            except Exception as e:
                print(f"\n  ❌ Error: {e}")
                import traceback
                traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("Test Complete")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(test_recommendations())
