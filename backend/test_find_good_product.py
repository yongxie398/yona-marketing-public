"""
Find a product in a collection with multiple products
"""

import asyncio
import os
import httpx

STORE_DOMAIN = 'yona-prod.myshopify.com'
ACCESS_TOKEN = os.getenv('TEST_STORE_ACCESS_TOKEN', '')

async def find_product_with_collection():
    """Find a product that belongs to a collection with multiple products"""
    
    base_url = f"https://{STORE_DOMAIN}/admin/api/2024-01"
    headers = {
        "X-Shopify-Access-Token": ACCESS_TOKEN,
        "Content-Type": "application/json",
    }
    
    print("=" * 80)
    print("Finding Product with Multiple Products in Collection")
    print("=" * 80)
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Get all products
        print("\nStep 1: Getting all products...")
        response = await client.get(f"{base_url}/products.json?limit=50", headers=headers)
        
        if response.status_code != 200:
            print(f"❌ Error: {response.status_code}")
            return
        
        products = response.json().get('products', [])
        print(f"Found {len(products)} products")
        
        # For each product, check its collections
        print("\nStep 2: Checking collections for each product...")
        for product in products:
            product_id = product.get('id')
            product_title = product.get('title')
            
            # Get collects for this product
            response2 = await client.get(
                f"{base_url}/collects.json?product_id={product_id}",
                headers=headers
            )
            
            if response2.status_code == 200:
                collects = response2.json().get('collects', [])
                
                if collects:
                    collection_id = collects[0].get('collection_id')
                    
                    # Get products in this collection
                    response3 = await client.get(
                        f"{base_url}/products.json?collection_id={collection_id}&limit=10",
                        headers=headers
                    )
                    
                    if response3.status_code == 200:
                        collection_products = response3.json().get('products', [])
                        
                        if len(collection_products) > 1:
                            print(f"\n✅ FOUND!")
                            print(f"   Product: {product_title} (ID: {product_id})")
                            print(f"   Collection ID: {collection_id}")
                            print(f"   Products in collection: {len(collection_products)}")
                            print(f"   Other products in same collection:")
                            for p in collection_products[:5]:
                                if p.get('id') != product_id:
                                    print(f"     - {p.get('title')} (ID: {p.get('id')})")
                            return product_id
        
        print("\n⚠️ No product found in a collection with multiple products")
        return None

if __name__ == '__main__':
    product_id = asyncio.run(find_product_with_collection())
    if product_id:
        print(f"\nUse this product ID for testing: {product_id}")
