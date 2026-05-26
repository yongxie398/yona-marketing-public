"""
Manual test of recommendation engine with real store
Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5
"""

import asyncio
import os

# Set environment variables for the test
os.environ['TEST_STORE_DOMAIN'] = 'yona-prod.myshopify.com'
os.environ['TEST_STORE_ACCESS_TOKEN'] = os.getenv('TEST_STORE_ACCESS_TOKEN', '')
# Using a common product ID - you may need to adjust this
os.environ['TEST_PRODUCT_ID'] = '7234498203810'

from app.services.recommendation_service import recommendation_service

async def test_recommendations():
    print("=" * 80)
    print("Testing Recommendation Engine with Real Store")
    print("=" * 80)
    print(f"Store Domain: {os.environ['TEST_STORE_DOMAIN']}")
    print(f"Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    print(f"Product ID: {os.environ['TEST_PRODUCT_ID']}")
    print()
    
    domain = os.environ['TEST_STORE_DOMAIN']
    token = os.environ['TEST_STORE_ACCESS_TOKEN']
    product_id = int(os.environ['TEST_PRODUCT_ID'])
    
    # Test 1: Get collection ID
    print("Test 1: Getting collection ID for product...")
    collection_id = await recommendation_service._get_collection_id_for_product(
        domain, token, product_id
    )
    print(f"  Collection ID: {collection_id}")
    print()
    
    if not collection_id:
        print("  ⚠️ Product not in any collection - cannot generate recommendations")
        return
    
    # Test 2: Get products from collection
    print("Test 2: Getting products from collection...")
    products = await recommendation_service._get_products_from_collection(
        domain, token, collection_id
    )
    print(f"  Found {len(products)} products in collection")
    if products:
        print(f"  First product: {products[0].get('title', 'N/A')}")
    print()
    
    # Test 3: Get recommendations
    print("Test 3: Getting recommendations...")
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
            print(f"       Image: {rec.image_url[:50]}..." if rec.image_url else "       No image")
    else:
        print("  ⚠️ No recommendations found")
    print()
    
    # Test 4: Format as HTML
    if recommendations:
        print("Test 4: Formatting as HTML...")
        html = recommendation_service.format_recommendations_for_email(
            recommendations, domain
        )
        print(f"  Generated HTML length: {len(html)} characters")
        print(f"  Preview (first 500 chars):")
        print(f"  {html[:500]}...")
    
    print()
    print("=" * 80)
    print("Test Complete!")
    print("=" * 80)

if __name__ == '__main__':
    asyncio.run(test_recommendations())
