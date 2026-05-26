"""
Test script to diagnose Shopify API issues with collects endpoint
"""

import asyncio
import sys
import json
import httpx

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

async def test_shopify_api():
    """Test Shopify API endpoints directly"""
    
    store_id = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
    product_id = 10236852404512  # The Collection Snowboard: Oxygen
    collection_id = 513056735520  # Hydrogen collection
    
    print("=" * 80)
    print("Testing Shopify API Directly")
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
        
        headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json",
        }
        
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Test 1: Get collects for product
            print(f"\n[Test 1] Get collects for product {product_id}")
            url = f"https://{store_domain}/admin/api/2024-01/collects.json?product_id={product_id}"
            print(f"  URL: {url}")
            try:
                response = await client.get(url, headers=headers)
                print(f"  Status: {response.status_code}")
                print(f"  Response: {response.text[:500]}")
                
                if response.status_code == 200:
                    data = response.json()
                    collects = data.get('collects', [])
                    print(f"  Collects found: {len(collects)}")
                    for c in collects:
                        print(f"    - Collection ID: {c.get('collection_id')}, Product ID: {c.get('product_id')}")
                else:
                    print(f"  ❌ Error: {response.status_code}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
            
            # Test 2: Get all collects (limited)
            print(f"\n[Test 2] Get all collects (first 10)")
            url = f"https://{store_domain}/admin/api/2024-01/collects.json?limit=10"
            print(f"  URL: {url}")
            try:
                response = await client.get(url, headers=headers)
                print(f"  Status: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    collects = data.get('collects', [])
                    print(f"  Total collects returned: {len(collects)}")
                    for c in collects[:5]:
                        print(f"    - Collection ID: {c.get('collection_id')}, Product ID: {c.get('product_id')}")
                else:
                    print(f"  ❌ Error: {response.status_code}")
                    print(f"  Response: {response.text[:500]}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
            
            # Test 3: Get collection details
            print(f"\n[Test 3] Get collection {collection_id} details")
            url = f"https://{store_domain}/admin/api/2024-01/collections/{collection_id}.json"
            print(f"  URL: {url}")
            try:
                response = await client.get(url, headers=headers)
                print(f"  Status: {response.status_code}")
                print(f"  Response: {response.text[:500]}")
                
                if response.status_code == 200:
                    data = response.json()
                    collection = data.get('collection', {})
                    print(f"  Collection Title: {collection.get('title')}")
                    print(f"  Collection Handle: {collection.get('handle')}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
            
            # Test 4: Get products from collection
            print(f"\n[Test 4] Get products from collection {collection_id}")
            url = f"https://{store_domain}/admin/api/2024-01/products.json?collection_id={collection_id}&limit=10"
            print(f"  URL: {url}")
            try:
                response = await client.get(url, headers=headers)
                print(f"  Status: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    products = data.get('products', [])
                    print(f"  Products in collection: {len(products)}")
                    for p in products:
                        print(f"    - {p.get('title')} (ID: {p.get('id')})")
                else:
                    print(f"  ❌ Error: {response.status_code}")
                    print(f"  Response: {response.text[:500]}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
            
            # Test 5: Get product details
            print(f"\n[Test 5] Get product {product_id} details")
            url = f"https://{store_domain}/admin/api/2024-01/products/{product_id}.json"
            print(f"  URL: {url}")
            try:
                response = await client.get(url, headers=headers)
                print(f"  Status: {response.status_code}")
                
                if response.status_code == 200:
                    data = response.json()
                    product = data.get('product', {})
                    print(f"  Product Title: {product.get('title')}")
                    print(f"  Product Handle: {product.get('handle')}")
                    print(f"  Product Type: {product.get('product_type')}")
                else:
                    print(f"  ❌ Error: {response.status_code}")
                    print(f"  Response: {response.text[:500]}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
            
            # Test 6: Try GraphQL API as alternative
            print(f"\n[Test 6] Try GraphQL API to get collection for product")
            url = f"https://{store_domain}/admin/api/2024-01/graphql.json"
            query = {
                "query": f"""
                query {{
                    product(id: "gid://shopify/Product/{product_id}") {{
                        id
                        title
                        collections(first: 5) {{
                            edges {{
                                node {{
                                    id
                                    title
                                    handle
                                }}
                            }}
                        }}
                    }}
                }}
                """
            }
            print(f"  URL: {url}")
            print(f"  Query: {json.dumps(query, indent=2)[:200]}...")
            try:
                response = await client.post(url, headers=headers, json=query)
                print(f"  Status: {response.status_code}")
                print(f"  Response: {response.text[:800]}")
            except Exception as e:
                print(f"  ❌ Exception: {e}")
    
    print("\n" + "=" * 80)
    print("Test Complete")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(test_shopify_api())
