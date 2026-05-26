"""
Debug script to trace through recommendation service step by step
"""

import asyncio
import sys
import json
import logging

# Enable debug logging
logging.basicConfig(level=logging.DEBUG)

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine
from app.services.recommendation_service import recommendation_service

async def debug_recommendation_service():
    """Debug the recommendation service step by step"""
    
    store_id = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
    product_id = 10236852404512  # The Collection Snowboard: Oxygen
    purchased_product_ids = [10236852404512, 10236851781920]
    
    print("=" * 80)
    print("Debugging Recommendation Service")
    print("=" * 80)
    
    with Session(engine) as session:
        # Get store credentials
        result = session.execute(
            text("SELECT domain, access_token FROM stores WHERE id = :store_id"),
            {"store_id": store_id}
        )
        store_row = result.fetchone()
        
        if not store_row:
            print("❌ Store not found!")
            return
        
        store_domain = store_row[0]
        access_token = store_row[1]
        
        print(f"\n[Store Configuration]")
        print(f"  Domain: {store_domain}")
        print(f"  Has Access Token: {bool(access_token)}")
        
        if not access_token:
            print("❌ No access token available!")
            return
        
        # Step 1: Test _get_collection_id_for_product
        print(f"\n[Step 1] Testing _get_collection_id_for_product")
        print(f"  Product ID: {product_id}")
        print(f"  Store Domain: {store_domain}")
        
        try:
            collection_id = await recommendation_service._get_collection_id_for_product(
                store_domain, access_token, product_id
            )
            print(f"  Result: Collection ID = {collection_id}")
        except Exception as e:
            print(f"  ❌ Exception: {e}")
            import traceback
            traceback.print_exc()
        
        # Step 2: Test _get_products_from_collection
        if collection_id:
            print(f"\n[Step 2] Testing _get_products_from_collection")
            print(f"  Collection ID: {collection_id}")
            
            try:
                products = await recommendation_service._get_products_from_collection(
                    store_domain, access_token, collection_id
                )
                print(f"  Result: {len(products)} products found")
                for p in products[:3]:
                    print(f"    - {p.get('title')} (ID: {p.get('id')})")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
                import traceback
                traceback.print_exc()
        
        # Step 3: Test _filter_products
        if products:
            print(f"\n[Step 3] Testing _filter_products")
            print(f"  Products: {len(products)}")
            print(f"  Exclude IDs: {purchased_product_ids}")
            
            try:
                filtered = recommendation_service._filter_products(products, purchased_product_ids)
                print(f"  Result: {len(filtered)} products after filtering")
                for p in filtered[:3]:
                    print(f"    - {p.get('title')} (ID: {p.get('id')})")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
                import traceback
                traceback.print_exc()
        
        # Step 4: Test full get_recommendations
        print(f"\n[Step 4] Testing full get_recommendations")
        print(f"  Product ID: {product_id}")
        print(f"  Purchased IDs: {purchased_product_ids}")
        
        try:
            recs = await recommendation_service.get_recommendations(
                store_domain=store_domain,
                access_token=access_token,
                product_id=product_id,
                purchased_product_ids=purchased_product_ids
            )
            print(f"  Result: {len(recs)} recommendations")
            for i, rec in enumerate(recs):
                print(f"    {i+1}. {rec.title} (${rec.price}) - {rec.handle}")
        except Exception as e:
            print(f"  ❌ Exception: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("Debug Complete")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(debug_recommendation_service())
