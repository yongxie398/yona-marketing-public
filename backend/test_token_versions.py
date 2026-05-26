"""
Test Shopify access token with different API versions
"""

import asyncio
import os
import httpx

STORE_DOMAIN = 'yona-prod.myshopify.com'
ACCESS_TOKEN = os.getenv('TEST_STORE_ACCESS_TOKEN', '')

async def test_api_versions():
    """Test token with different Shopify API versions"""
    
    versions = ['2023-01', '2023-07', '2023-10', '2024-01', '2024-04', '2024-07']
    headers = {
        "X-Shopify-Access-Token": ACCESS_TOKEN,
        "Content-Type": "application/json",
    }
    
    print("=" * 80)
    print("Testing Access Token with Different API Versions")
    print("=" * 80)
    print(f"Store: {STORE_DOMAIN}")
    print(f"Token: {ACCESS_TOKEN[:20]}...")
    print()
    
    for version in versions:
        base_url = f"https://{STORE_DOMAIN}/admin/api/{version}"
        print(f"\nTesting API Version: {version}")
        print("-" * 40)
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Test shop endpoint
                response = await client.get(f"{base_url}/shop.json", headers=headers)
                print(f"  /shop.json: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    shop = data.get('shop', {})
                    print(f"  ✅ SUCCESS!")
                    print(f"     Shop Name: {shop.get('name')}")
                    print(f"     Shop ID: {shop.get('id')}")
                    print(f"     Plan: {shop.get('plan_name')}")
                    
                    # Test products
                    response2 = await client.get(f"{base_url}/products.json?limit=1", headers=headers)
                    print(f"  /products.json: {response2.status_code}")
                    if response2.status_code == 200:
                        data2 = response2.json()
                        products = data2.get('products', [])
                        if products:
                            print(f"     Sample Product: {products[0].get('title')} (ID: {products[0].get('id')})")
                    
                    # Test collects
                    if products:
                        product_id = products[0].get('id')
                        response3 = await client.get(
                            f"{base_url}/collects.json?product_id={product_id}", 
                            headers=headers
                        )
                        print(f"  /collects.json: {response3.status_code}")
                        if response3.status_code == 200:
                            data3 = response3.json()
                            collects = data3.get('collects', [])
                            print(f"     Product belongs to {len(collects)} collections")
                    
                    break  # Stop if we found a working version
                elif response.status_code == 401:
                    print(f"  ❌ Unauthorized - Token invalid for this version")
                else:
                    print(f"  ❌ Error: {response.status_code}")
                    print(f"     {response.text[:200]}")
                    
        except Exception as e:
            print(f"  ❌ Exception: {e}")
    
    print("\n" + "=" * 80)

if __name__ == '__main__':
    asyncio.run(test_api_versions())
