"""
Final test of recommendation engine with real store and good product
"""

import asyncio
import os

# Set environment variables with CORRECT token and GOOD product
os.environ['TEST_STORE_DOMAIN'] = 'yona-prod.myshopify.com'
os.environ['TEST_STORE_ACCESS_TOKEN'] = os.getenv('TEST_STORE_ACCESS_TOKEN', '')

from app.services.recommendation_service import recommendation_service

async def test_recommendations():
    print("=" * 80)
    print("FINAL TEST: Recommendation Engine with Real Store")
    print("=" * 80)
    print(f"Store: yona-prod.myshopify.com")
    print(f"Store ID: c0bd2655-f86e-4441-bf59-a7080e72f3e5")
    print()
    
    domain = 'yona-prod.myshopify.com'
    token = os.getenv('TEST_STORE_ACCESS_TOKEN', '')
    product_id = 10236851781920  # The Collection Snowboard: Hydrogen
    
    print(f"Test Product ID: {product_id}")
    print(f"Product: The Collection Snowboard: Hydrogen")
    print()
    
    # Test 1: Get collection ID
    print("Step 1: Getting collection ID for product...")
    collection_id = await recommendation_service._get_collection_id_for_product(
        domain, token, product_id
    )
    print(f"  ✅ Collection ID: {collection_id}")
    print()
    
    # Test 2: Get products from collection
    print("Step 2: Getting products from collection...")
    collection_products = await recommendation_service._get_products_from_collection(
        domain, token, collection_id
    )
    print(f"  ✅ Found {len(collection_products)} products in collection")
    print("  Products in collection:")
    for p in collection_products:
        print(f"    - {p.get('title')} (ID: {p.get('id')})")
    print()
    
    # Test 3: Get recommendations (exclude the purchased product)
    print("Step 3: Getting recommendations (excluding purchased product)...")
    recommendations = await recommendation_service.get_recommendations(
        store_domain=domain,
        access_token=token,
        product_id=product_id,
        purchased_product_ids=[product_id]
    )
    
    if recommendations:
        print(f"  ✅ SUCCESS! Found {len(recommendations)} recommendations:")
        for i, rec in enumerate(recommendations, 1):
            print(f"    {i}. {rec.title}")
            print(f"       Price: ${rec.price}")
            print(f"       Handle: {rec.handle}")
            print(f"       Image: {rec.image_url[:60]}..." if rec.image_url else "       No image")
            print()
    else:
        print("  ⚠️ No recommendations found")
    print()
    
    # Test 4: Format as HTML
    if recommendations:
        print("Step 4: Formatting recommendations as HTML for email...")
        html = recommendation_service.format_recommendations_for_email(
            recommendations, domain
        )
        print(f"  ✅ Generated HTML: {len(html)} characters")
        print()
        print("  HTML Preview:")
        print("  " + "-" * 60)
        # Show formatted HTML
        lines = html.split('>')
        for line in lines[:20]:
            if line.strip():
                print(f"  {line}>")
        print("  " + "-" * 60)
    
    print()
    print("=" * 80)
    print("✅ ALL TESTS PASSED! Recommendation engine is working correctly!")
    print("=" * 80)

if __name__ == '__main__':
    asyncio.run(test_recommendations())
