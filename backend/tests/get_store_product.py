"""
Get a real product ID from the specific store for testing

Usage:
    python tests/get_store_product.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.recommendation_service import recommendation_service

# Store details
STORE_DOMAIN = "yona-prod.myshopify.com"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"


async def get_products_from_store():
    """Fetch products from the store using Shopify API"""
    
    print("=" * 60)
    print("Fetching Products from Store")
    print(f"Store: {STORE_DOMAIN}")
    print("=" * 60)
    
    # Get access token from environment or database
    from app.db import engine
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    
    with Session(engine) as session:
        result = session.execute(
            text("SELECT access_token FROM stores WHERE id = :store_id"),
            {"store_id": STORE_ID}
        )
        row = result.fetchone()
        access_token = row[0] if row else None
    
    if not access_token:
        print("❌ No access token found")
        return
    
    print(f"✅ Access token retrieved: {access_token[:30]}...")
    
    # Try to get products using Shopify GraphQL
    try:
        from app.services.shopify_graphql_service import shopify_graphql_service
        
        # Fetch products
        products = await shopify_graphql_service.fetch_products(
            shop_domain=STORE_DOMAIN,
            access_token=access_token,
            limit=10
        )
        
        if products:
            print(f"\n✅ Found {len(products)} products:")
            for i, product in enumerate(products[:5], 1):
                print(f"\n{i}. {product.get('title', 'N/A')}")
                print(f"   ID: {product.get('id', 'N/A')}")
                print(f"   Handle: {product.get('handle', 'N/A')}")
                if product.get('variants'):
                    variant = product['variants'][0]
                    print(f"   Price: ${variant.get('price', 'N/A')}")
        else:
            print("\n⚠️ No products found")
            
    except Exception as e:
        print(f"\n❌ Error fetching products: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(get_products_from_store())
