"""
Test to verify product info is correctly extracted from trigger_event.payload
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.services.message_builders.image_processor import ProductImageProcessor


async def test_build_cart_variables():
    """Test that build_cart_variables correctly extracts line_items from trigger_event.payload"""
    
    print("=" * 80)
    print("TESTING PRODUCT INFO EXTRACTION FROM trigger_event.payload")
    print("=" * 80)
    
    # Mock service for testing
    class MockService:
        logger = type('obj', (object,), {'info': print, 'warning': print})()
    
    # Test case 1: line_items in trigger_event.payload (checkout abandonment scenario)
    print("\n📋 Test Case 1: line_items in trigger_event.payload")
    context_with_trigger_event = {
        "cart": {},  # Empty cart
        "event_payload": {},  # Empty event_payload
        "trigger_event": {
            "id": "event-123",
            "payload": {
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
                "customer": {
                    "first_name": "Steven"
                }
            }
        }
    }
    
    store = {"id": "store-123", "access_token": None, "domain": None}
    
    variables = await ProductImageProcessor.build_cart_variables(
        context_with_trigger_event,
        store,
        MockService()
    )
    
    print(f"   Cart count: {variables.get('cart_count')}")
    print(f"   Subtotal: {variables.get('subtotal')}")
    print(f"   Cart items: {variables.get('cart_items')}")
    print(f"   Product rows HTML length: {len(variables.get('product_rows', ''))}")
    
    assert variables['cart_count'] == '2', f"Expected cart_count='2', got '{variables['cart_count']}'"
    assert variables['subtotal'] == '$109.97', f"Expected subtotal='$109.97', got '{variables['subtotal']}'"
    assert 'Premium Yoga Mat' in variables['cart_items'], "Expected 'Premium Yoga Mat' in cart_items"
    assert 'Resistance Bands Set' in variables['cart_items'], "Expected 'Resistance Bands Set' in cart_items"
    print("   ✅ Test Case 1 PASSED - line_items extracted from trigger_event.payload")
    
    # Test case 2: line_items in cart (normal cart abandonment scenario)
    print("\n📋 Test Case 2: line_items in cart (normal scenario)")
    context_with_cart = {
        "cart": {
            "line_items": [
                {
                    "id": "line_item_3",
                    "product_id": "prod_789",
                    "title": "Water Bottle",
                    "quantity": 1,
                    "price": "19.99",
                    "image": "https://example.com/bottle.jpg"
                }
            ]
        },
        "event_payload": {},
        "trigger_event": {}
    }
    
    variables2 = await ProductImageProcessor.build_cart_variables(
        context_with_cart,
        store,
        MockService()
    )
    
    print(f"   Cart count: {variables2.get('cart_count')}")
    print(f"   Subtotal: {variables2.get('subtotal')}")
    
    assert variables2['cart_count'] == '1', f"Expected cart_count='1', got '{variables2['cart_count']}'"
    assert variables2['subtotal'] == '$19.99', f"Expected subtotal='$19.99', got '{variables2['subtotal']}'"
    print("   ✅ Test Case 2 PASSED - line_items extracted from cart")
    
    # Test case 3: line_items in event_payload (fallback scenario)
    print("\n📋 Test Case 3: line_items in event_payload (fallback)")
    context_with_event_payload = {
        "cart": {},
        "event_payload": {
            "line_items": [
                {
                    "id": "line_item_4",
                    "product_id": "prod_abc",
                    "title": "T-Shirt",
                    "quantity": 1,
                    "price": "29.99",
                    "image": "https://example.com/tshirt.jpg"
                }
            ]
        },
        "trigger_event": {}
    }
    
    variables3 = await ProductImageProcessor.build_cart_variables(
        context_with_event_payload,
        store,
        MockService()
    )
    
    print(f"   Cart count: {variables3.get('cart_count')}")
    print(f"   Subtotal: {variables3.get('subtotal')}")
    
    assert variables3['cart_count'] == '1', f"Expected cart_count='1', got '{variables3['cart_count']}'"
    assert variables3['subtotal'] == '$29.99', f"Expected subtotal='$29.99', got '{variables3['subtotal']}'"
    print("   ✅ Test Case 3 PASSED - line_items extracted from event_payload")
    
    # Test case 4: No line_items anywhere (empty cart scenario)
    print("\n📋 Test Case 4: No line_items anywhere (empty cart)")
    context_empty = {
        "cart": {},
        "event_payload": {},
        "trigger_event": {},
        "product": {
            "title": "Featured Product",
            "price": "99.99"
        }
    }
    
    variables4 = await ProductImageProcessor.build_cart_variables(
        context_empty,
        store,
        MockService()
    )
    
    print(f"   Cart count: {variables4.get('cart_count')}")
    print(f"   Subtotal: {variables4.get('subtotal')}")
    
    assert variables4['cart_count'] == '1', f"Expected cart_count='1', got '{variables4['cart_count']}'"
    assert variables4['subtotal'] == '$99.99', f"Expected subtotal='$99.99', got '{variables4['subtotal']}'"
    print("   ✅ Test Case 4 PASSED - Fallback to product when no line_items")
    
    print("\n" + "=" * 80)
    print("ALL TESTS PASSED ✅")
    print("=" * 80)
    print("\nThe fix for product info not showing in checkout abandonment emails is working correctly!")
    print("Line items are now extracted from trigger_event.payload as a fallback.")


if __name__ == "__main__":
    asyncio.run(test_build_cart_variables())
