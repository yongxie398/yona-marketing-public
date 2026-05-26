"""
Test recommendation engine with correct access token
Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""

import asyncio
import os

# Set environment variables with CORRECT token
os.environ['TEST_STORE_DOMAIN'] = 'yona-prod.myshopify.com'
os.environ['TEST_STORE_ACCESS_TOKEN'] = os.getenv('TEST_STORE_ACCESS_TOKEN', '')
os.environ['TEST_PRODUCT_ID'] = '7234498203810'  # We'll find a valid one

from app.services.recommendation_service import recommendation_service

async def test_recommendations():
    print("=" * 80)
    print("Testing Recommendation Engine with Real Store (CORRECT TOKEN)")
    print("=" * 80)
    print(f"Store Domain: {os.environ['TEST_STORE_DOMAIN']}")
    print(f"Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    print(f"Token Length: {len(os.environ['TEST_STORE_ACCESS_TOKEN'])} chars")
    print()
    
    domain = os.environ['TEST_STORE_DOMAIN']
    token = os.environ['TEST_STORE_ACCESS_TOKEN']
    
    # First, let's find a valid product by listing products
    print("Step 1: Finding valid products from store...")
    import httpx
    
    base_url = f"https://{domain}/admin/api/2024-01"
    headers = {
        "X-Shopify-Access-Token": token,
        "Content-Type": "application/json",
    }
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Get products list
        response = await client.get(f"{base_url}/products.json?limit=5", headers=headers)
        print(f"  Products API Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            products = data.get('products', [])
            print(f"  Found {len(products)} products")
            
            if products:
                # Use the first product
                product_id = products[0].get('id')
                product_title = products[0].get('title')
                print(f"  Using Product: {product_title} (ID: {product_id})")
                print()
                
                # Test 1: Get collection ID
                print("Step 2: Getting collection ID for product...")
                collection_id = await recommendation_service._get_collection_id_for_product(
                    domain, token, product_id
                )
                print(f"  Collection ID: {collection_id}")
                print()
                
                if not collection_id:
                    print("  ⚠️ Product not in any collection - cannot generate recommendations")
                    return
                
                # Test 2: Get products from collection
                print("Step 3: Getting products from collection...")
                collection_products = await recommendation_service._get_products_from_collection(
                    domain, token, collection_id
                )
                print(f"  Found {len(collection_products)} products in collection")
                if collection_products:
                    print(f"  First product: {collection_products[0].get('title', 'N/A')}")
                print()
                
                # Test 3: Get recommendations
                print("Step 4: Getting recommendations...")
                recommendations = await recommendation_service.get_recommendations(
                    store_domain=domain,
                    access_token=token,
                    product_id=product_id,
                    purchased_product_ids=[product_id]
                )
                
                if recommendations:
                    print(f"  ✅ Found {len(recommendations)} recommendations:")
                    for i, rec in enumerate(recommendations, 1):
                        print(f"    {i}. {rec.title} - ${rec.price}")
                        print(f"       Handle: {rec.handle}")
                        if rec.image_url:
                            print(f"       Image: {rec.image_url[:50]}...")
                else:
                    print("  ⚠️ No recommendations found")
                print()
                
                # Test 4: Format as HTML
                if recommendations:
                    print("Step 5: Formatting as HTML...")
                    html = recommendation_service.format_recommendations_for_email(
                        recommendations, domain
                    )
                    print(f"  Generated HTML length: {len(html)} characters")
                    print(f"  Preview (first 500 chars):")
                    print(f"  {html[:500]}...")
            else:
                print("  ❌ No products found in store")
        else:
            print(f"  ❌ API Error: {response.status_code}")
            print(f"  Response: {response.text[:200]}")
    
    print()
    print("=" * 80)
    print("Test Complete!")
    print("=" * 80)

if __name__ == '__main__':
    asyncio.run(test_recommendations())
