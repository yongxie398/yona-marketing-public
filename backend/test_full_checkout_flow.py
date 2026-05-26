"""
Comprehensive test for checkout abandonment email with product info and first name
"""

import asyncio
import sys
import os
from datetime import datetime, timezone
from uuid import uuid4

sys.path.insert(0, os.path.dirname(__file__))

from app.db import engine
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services.message_builders import VariableBuilderFactory, MessageBuilderContext
from app.services.message_builders.image_processor import ProductImageProcessor

# Mock service for testing
class MockService:
    logger = type('obj', (object,), {'info': print, 'warning': print, 'error': print})()

STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"
CUSTOMER_ID = "0c0aaf31-57ac-4e71-bca8-05820a31ec1c"

async def test_variable_builder():
    """Test that the variable builder correctly extracts data from context"""
    
    print("=" * 80)
    print("TESTING CHECKOUT ABANDONMENT VARIABLE BUILDER")
    print("=" * 80)
    
    # Create a context similar to what would be stored in ai_contexts
    context = {
        "customer": {
            "id": CUSTOMER_ID,
            "email": "yongxie398@gmail.com",
            "first_name": "steven",
            "last_name": "xie"
        },
        "store": {
            "id": STORE_ID,
            "domain": "yona-prod.myshopify.com",
            "name": "Yona Test Store"
        },
        "trigger_event": {
            "id": str(uuid4()),
            "event_type": "checkout_started",
            "payload": {
                "customer": {
                    "id": 10230848192800,
                    "email": "yongxie398@gmail.com",
                    "first_name": "steven",
                    "last_name": "xie"
                },
                "line_items": [
                    {
                        "id": "line_item_1",
                        "product_id": "prod_123",
                        "variant_id": "var_123",
                        "title": "Premium Yoga Mat",
                        "quantity": 1,
                        "price": "59.99",
                        "image": "https://example.com/yoga-mat.jpg"
                    },
                    {
                        "id": "line_item_2",
                        "product_id": "prod_456",
                        "variant_id": "var_456",
                        "title": "Resistance Bands Set",
                        "quantity": 2,
                        "price": "24.99",
                        "image": "https://example.com/bands.jpg"
                    }
                ],
                "subtotal_price": "109.97",
                "total_price": "119.97",
                "currency": "USD",
                "abandoned_checkout_url": f'https://yona-prod.myshopify.com/checkouts/{uuid4()}',
                "checkout_id": str(uuid4())
            }
        }
    }
    
    # Create builder context
    builder_context = MessageBuilderContext(
        context=context,
        service=MockService(),
        campaign_type="checkout_abandonment"
    )
    
    # Get the checkout abandonment variable builder
    builder = VariableBuilderFactory.get_builder("checkout_abandonment")
    
    # Build variables
    print("\nBuilding variables...")
    variables = await builder.build(builder_context)
    
    # Verify variables
    print("\n" + "=" * 80)
    print("VERIFICATION RESULTS")
    print("=" * 80)
    
    # Check first_name
    first_name = variables.get('first_name')
    print(f"\n1. Customer first_name: {first_name}")
    if first_name == 'steven':
        print("   ✅ PASS - first_name is correct")
    else:
        print(f"   ❌ FAIL - Expected 'steven', got '{first_name}'")
    
    # Check cart_count
    cart_count = variables.get('cart_count')
    print(f"\n2. Cart count: {cart_count}")
    if cart_count == '2':
        print("   ✅ PASS - cart_count is correct")
    else:
        print(f"   ❌ FAIL - Expected '2', got '{cart_count}'")
    
    # Check subtotal
    subtotal = variables.get('subtotal')
    print(f"\n3. Subtotal: {subtotal}")
    if subtotal == '$109.97':
        print("   ✅ PASS - subtotal is correct")
    else:
        print(f"   ❌ FAIL - Expected '$109.97', got '{subtotal}'")
    
    # Check cart_value
    cart_value = variables.get('cart_value')
    print(f"\n4. Cart value: {cart_value}")
    if cart_value == '$109.97':
        print("   ✅ PASS - cart_value is correct")
    else:
        print(f"   ❌ FAIL - Expected '$109.97', got '{cart_value}'")
    
    # Check product_rows
    product_rows = variables.get('product_rows', '')
    print(f"\n5. Product rows HTML length: {len(product_rows)}")
    if len(product_rows) > 0:
        print("   ✅ PASS - product_rows has content")
        if 'Premium Yoga Mat' in product_rows:
            print("   ✅ PASS - Premium Yoga Mat found in product_rows")
        else:
            print("   ❌ FAIL - Premium Yoga Mat not found in product_rows")
        if 'Resistance Bands Set' in product_rows:
            print("   ✅ PASS - Resistance Bands Set found in product_rows")
        else:
            print("   ❌ FAIL - Resistance Bands Set not found in product_rows")
    else:
        print("   ❌ FAIL - product_rows is empty")
    
    # Check cart_items
    cart_items = variables.get('cart_items', '')
    print(f"\n6. Cart items:\n{cart_items}")
    if 'Premium Yoga Mat' in cart_items and 'Resistance Bands Set' in cart_items:
        print("   ✅ PASS - Both products found in cart_items")
    else:
        print("   ❌ FAIL - Products not found in cart_items")
    
    print("\n" + "=" * 80)
    print("TEST COMPLETED")
    print("=" * 80)
    
    return variables


if __name__ == "__main__":
    asyncio.run(test_variable_builder())
