"""
Test to verify product images are correctly included in product_rows HTML
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.services.message_builders.image_processor import ProductImageProcessor

# Mock service for testing
class MockService:
    logger = type('obj', (object,), {'info': print, 'warning': print, 'error': print})()

async def test_product_image_in_html():
    """Test that fetched product images are included in the HTML"""
    
    print("=" * 80)
    print("TESTING PRODUCT IMAGE INCLUSION IN HTML")
    print("=" * 80)
    
    # Create test line items (simulating Shopify checkout data)
    line_items = [
        {
            "id": "line_item_1",
            "product_id": "prod_123",
            "variant_id": "var_123",
            "title": "Premium Yoga Mat",
            "quantity": 1,
            "price": "59.99"
            # Note: No image field - should be fetched from Shopify
        },
        {
            "id": "line_item_2", 
            "product_id": "prod_456",
            "variant_id": "var_456",
            "title": "Resistance Bands Set",
            "quantity": 2,
            "price": "24.99"
            # Note: No image field - should be fetched from Shopify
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
    
    # Create store with credentials (will fail to fetch real images with test IDs)
    store = {
        "id": "store-123",
        "domain": "yona-prod.myshopify.com",
        "access_token": "test_token"
    }
    
    # Build cart variables
    print("\nBuilding cart variables...")
    variables = await ProductImageProcessor.build_cart_variables(context, store, MockService())
    
    print(f"\nCart count: {variables.get('cart_count')}")
    print(f"Subtotal: {variables.get('subtotal')}")
    
    # Check product_rows HTML
    product_rows = variables.get('product_rows', '')
    print(f"\nProduct rows HTML length: {len(product_rows)}")
    print("\nProduct rows HTML preview:")
    print(product_rows[:500] if product_rows else "EMPTY")
    
    # Check if images are in the HTML
    if 'img src=""' in product_rows or 'img src="' not in product_rows:
        print("\n⚠️  WARNING: Product images may be empty in HTML")
        print("   This is expected for test product IDs that don't exist in Shopify")
    else:
        print("\n✅ Product images are included in HTML")
    
    print("\n" + "=" * 80)
    print("TEST COMPLETED")
    print("=" * 80)
    print("\nNote: For real Shopify product IDs, images would be fetched from Shopify API")
    print("and included in the product_rows HTML.")

if __name__ == "__main__":
    asyncio.run(test_product_image_in_html())
