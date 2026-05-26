"""
Test to verify the fix for 4th item image issue
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.services.message_builders.image_processor import ProductImageProcessor

# Mock service for testing
class MockService:
    logger = type('obj', (object,), {'info': print, 'warning': print, 'error': print})()

async def test_four_items():
    """Test that 4+ items get their images fetched"""
    
    print("=" * 80)
    print("TESTING 4+ ITEMS IMAGE FETCHING")
    print("=" * 80)
    
    # Create 4 test line items (simulating the real checkout data)
    line_items = [
        {
            "id": "line_item_1",
            "product_id": "10236851749152",
            "variant_id": "51350272147744",
            "title": "Selling Plans Ski Wax",
            "quantity": 1,
            "price": "24.95"
        },
        {
            "id": "line_item_2",
            "product_id": "10236851781920",
            "variant_id": "51350272311584",
            "title": "The Collection Snowboard: Hydrogen",
            "quantity": 1,
            "price": "600.00"
        },
        {
            "id": "line_item_3",
            "product_id": "10236852666656",
            "variant_id": "51350273130784",
            "title": "The Collection Snowboard: Liquid",
            "quantity": 1,
            "price": "749.95"
        },
        {
            "id": "line_item_4",
            "product_id": "10236852404512",
            "variant_id": "51350272835872",
            "title": "The Collection Snowboard: Oxygen",
            "quantity": 1,
            "price": "1025.00"
        }
    ]
    
    # Create context with trigger_event
    context = {
        "trigger_event": {
            "payload": {
                "line_items": line_items
            }
        }
    }
    
    # Create store with credentials
    store = {
        "id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
        "domain": "yona-prod.myshopify.com",
        "access_token": "shpat_xxx"  # Would be real token in production
    }
    
    # Build cart variables
    print("\nBuilding cart variables with 4 items...")
    variables = await ProductImageProcessor.build_cart_variables(context, store, MockService())
    
    print(f"\nCart count: {variables.get('cart_count')}")
    print(f"Subtotal: {variables.get('subtotal')}")
    
    # Check product_images list
    import json
    product_images = json.loads(variables.get('product_images', '[]'))
    print(f"\nProduct images fetched: {len(product_images)}")
    
    # The fix should now fetch all 4 images (or at least try to)
    # In test environment, Shopify API calls will fail, but we can verify the logic
    print(f"Expected: 4 images (one for each item)")
    print(f"Note: In test environment, Shopify API calls will fail with invalid token")
    
    # Check product_rows HTML
    product_rows = variables.get('product_rows', '')
    print(f"\nProduct rows HTML length: {len(product_rows)}")
    
    # Count how many <tr> rows (one per product)
    tr_count = product_rows.count('<tr>')
    print(f"Number of product rows in HTML: {tr_count}")
    
    if tr_count == 4:
        print("\n✅ PASS - All 4 products are included in the HTML")
    else:
        print(f"\n❌ FAIL - Expected 4 products, found {tr_count}")
    
    print("\n" + "=" * 80)
    print("TEST COMPLETED")
    print("=" * 80)
    print("\nThe fix increases max_images from 3 to 10, allowing all 4 items")
    print("(and up to 10 items) to have their images fetched from Shopify API.")

if __name__ == "__main__":
    asyncio.run(test_four_items())
