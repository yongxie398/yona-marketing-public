"""
Find a product with collection from ai_contexts

This script searches through ai_contexts to find a product that belongs to a collection.

Usage:
    python tests/find_product_with_collection.py
"""

import asyncio
import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.recommendation_service import recommendation_service
from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session

# Store ID
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
STORE_DOMAIN = "yona-prod.myshopify.com"


async def get_store_token():
    """Get store access token"""
    with Session(engine) as session:
        result = session.execute(
            text("SELECT access_token FROM stores WHERE id = :store_id"),
            {"store_id": STORE_ID}
        )
        row = result.fetchone()
        return row[0] if row else None


async def find_product_with_collection():
    """Find a product that has a collection"""
    
    print("=" * 60)
    print("Finding Product with Collection")
    print("=" * 60)
    
    # Get access token
    access_token = await get_store_token()
    if not access_token:
        print("❌ No access token found")
        return
    
    print(f"✅ Access token retrieved: {access_token[:30]}...")
    
    # Get all products from ai_contexts
    with Session(engine) as session:
        result = session.execute(
            text("""
                SELECT context_payload
                FROM ai_contexts
                WHERE store_id = :store_id
                LIMIT 50
            """),
            {"store_id": STORE_ID}
        )
        
        rows = result.fetchall()
        print(f"\nFound {len(rows)} ai_contexts rows")
        
        # Extract unique product IDs
        product_ids = set()
        for row in rows:
            if row[0]:
                try:
                    payload = row[0]
                    if isinstance(payload, str):
                        payload = json.loads(payload)
                    
                    trigger_event = payload.get('trigger_event', {})
                    event_payload = trigger_event.get('payload', {})
                    line_items = event_payload.get('line_items', [])
                    
                    for item in line_items:
                        product_id = item.get('product_id')
                        if product_id:
                            product_ids.add((str(product_id), item.get('title', 'Unknown')))
                except:
                    pass
        
        print(f"\nFound {len(product_ids)} unique products:")
        for pid, title in list(product_ids)[:10]:
            print(f"  - {pid}: {title}")
        
        # Check each product for collection
        print("\n" + "=" * 60)
        print("Checking products for collections...")
        print("=" * 60)
        
        for product_id, title in product_ids:
            try:
                # Try to get recommendations (this requires the product to have a collection)
                recommendations = await recommendation_service.get_recommendations(
                    store_domain=STORE_DOMAIN,
                    access_token=access_token,
                    product_id=int(product_id),
                    purchased_product_ids=[product_id]
                )
                
                if recommendations and len(recommendations) > 0:
                    print(f"\n✅ FOUND! Product with collection:")
                    print(f"   ID: {product_id}")
                    print(f"   Title: {title}")
                    print(f"   Recommendations: {len(recommendations)} products")
                    for rec in recommendations[:3]:
                        print(f"     - {rec.title} (${rec.price})")
                    return product_id, title
                
            except Exception as e:
                # Product has no collection or other error
                pass
        
        print("\n❌ No products with collections found in this store")
        print("   (Products may not be organized into collections)")
        return None, None


if __name__ == "__main__":
    product_id, title = asyncio.run(find_product_with_collection())
    
    if product_id:
        print(f"\n🎉 Use this product for testing:")
        print(f"   Product ID: {product_id}")
        print(f"   Title: {title}")
    else:
        print("\n⚠️ Could not find a product with collection")
