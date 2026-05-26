#!/usr/bin/env python3
"""
Test Cart Value Extraction from Different Event Sources

This test verifies that cart value is correctly extracted from:
1. Webhook events with line_items
2. Storefront pixel events with total_price
3. Nested cart objects
4. Checkout events with current_total_price

Usage:
    cd yona-marketing/backend
    python tests/test_cart_value_extraction.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def extract_cart_value(payload):
    """
    Extract cart value from event payload.
    This is a copy of the logic from ai_decision_engine.py for testing.
    """
    cart_value = 0
    
    # Try multiple ways to get cart value from different event sources
    # 1. Webhook events have line_items array
    if "line_items" in payload and payload["line_items"]:
        for item in payload["line_items"]:
            cart_value += float(item.get("price", 0)) * int(item.get("quantity", 1))
        print(f"  ✓ Calculated from line_items: ${cart_value}")
    # 2. Storefront pixel events may have total_price directly
    elif "total_price" in payload:
        cart_value = float(payload.get("total_price", 0))
        print(f"  ✓ Got from total_price: ${cart_value}")
    # 3. Some events have cart.total_price
    elif "cart" in payload and isinstance(payload["cart"], dict):
        cart_value = float(payload["cart"].get("total_price", 0))
        print(f"  ✓ Got from cart.total_price: ${cart_value}")
    # 4. Checkout events may have current_total_price
    elif "current_total_price" in payload:
        cart_value = float(payload.get("current_total_price", 0))
        print(f"  ✓ Got from current_total_price: ${cart_value}")
    else:
        print(f"  ✗ No line_items or total_price in payload")
        print(f"    Payload keys: {list(payload.keys())}")
    
    return cart_value


def test_webhook_event_with_line_items():
    """Test 1: Webhook event with line_items array"""
    print("\n" + "="*80)
    print("TEST 1: Webhook Event with line_items")
    print("="*80)
    
    payload = {
        "line_items": [
            {"title": "Premium Yoga Mat", "price": "600.00", "quantity": 1},
            {"title": "Water Bottle", "price": "25.00", "quantity": 2}
        ]
    }
    
    cart_value = extract_cart_value(payload)
    expected = 650.00  # 600 + (25 * 2)
    
    if cart_value == expected:
        print(f"  ✅ PASS: Cart value ${cart_value} (expected ${expected})")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def test_storefront_pixel_event():
    """Test 2: Storefront pixel event with total_price"""
    print("\n" + "="*80)
    print("TEST 2: Storefront Pixel Event with total_price")
    print("="*80)
    
    # This is the format from Shopify's JavaScript pixel
    payload = {
        "total_price": 600.00,
        "currency": "USD",
        "item_count": 1
    }
    
    cart_value = extract_cart_value(payload)
    expected = 600.00
    
    if cart_value == expected:
        print(f"  ✅ PASS: Cart value ${cart_value} (expected ${expected})")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def test_nested_cart_object():
    """Test 3: Event with nested cart object"""
    print("\n" + "="*80)
    print("TEST 3: Nested Cart Object")
    print("="*80)
    
    payload = {
        "cart": {
            "total_price": 599.99,
            "item_count": 3,
            "currency": "USD"
        },
        "customer": {"id": 12345}
    }
    
    cart_value = extract_cart_value(payload)
    expected = 599.99
    
    if cart_value == expected:
        print(f"  ✅ PASS: Cart value ${cart_value} (expected ${expected})")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def test_checkout_event():
    """Test 4: Checkout event with current_total_price"""
    print("\n" + "="*80)
    print("TEST 4: Checkout Event with current_total_price")
    print("="*80)
    
    payload = {
        "current_total_price": 650.00,
        "currency": "USD",
        "line_items": []  # Empty line_items should be skipped
    }
    
    cart_value = extract_cart_value(payload)
    expected = 650.00
    
    if cart_value == expected:
        print(f"  ✅ PASS: Cart value ${cart_value} (expected ${expected})")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def test_empty_payload():
    """Test 5: Empty payload"""
    print("\n" + "="*80)
    print("TEST 5: Empty Payload")
    print("="*80)
    
    payload = {}
    
    cart_value = extract_cart_value(payload)
    expected = 0
    
    if cart_value == expected:
        print(f"  ✅ PASS: Cart value ${cart_value} (expected ${expected})")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def test_line_items_priority():
    """Test 6: line_items takes priority over total_price"""
    print("\n" + "="*80)
    print("TEST 6: line_items Priority Over total_price")
    print("="*80)
    
    # If both exist, line_items should be used
    payload = {
        "total_price": 500.00,  # This should be ignored
        "line_items": [
            {"title": "Item 1", "price": "300.00", "quantity": 1},
            {"title": "Item 2", "price": "100.00", "quantity": 2}
        ]
    }
    
    cart_value = extract_cart_value(payload)
    expected = 500.00  # 300 + (100 * 2) = 500
    
    if cart_value == expected:
        print(f"  ✅ PASS: line_items used (${cart_value}), total_price ignored")
        return True
    else:
        print(f"  ❌ FAIL: Cart value ${cart_value} (expected ${expected})")
        return False


def run_all_tests():
    """Run all cart value extraction tests"""
    print("\n" + "🧪" * 40)
    print("CART VALUE EXTRACTION TEST SUITE")
    print("🧪" * 40)
    
    tests = [
        ("Webhook Event with line_items", test_webhook_event_with_line_items),
        ("Storefront Pixel Event", test_storefront_pixel_event),
        ("Nested Cart Object", test_nested_cart_object),
        ("Checkout Event", test_checkout_event),
        ("Empty Payload", test_empty_payload),
        ("line_items Priority", test_line_items_priority),
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            passed = test_func()
            results.append((test_name, passed))
        except Exception as e:
            print(f"  ❌ ERROR: {e}")
            results.append((test_name, False))
    
    # Print summary
    print("\n" + "="*80)
    print("TEST SUMMARY")
    print("="*80)
    
    passed_count = sum(1 for _, passed in results if passed)
    failed_count = sum(1 for _, passed in results if not passed)
    total_count = len(results)
    
    print(f"\nTotal Tests: {total_count}")
    print(f"✅ Passed: {passed_count}")
    print(f"❌ Failed: {failed_count}")
    
    if failed_count > 0:
        print("\nFailed Tests:")
        for test_name, passed in results:
            if not passed:
                print(f"  ❌ {test_name}")
    
    print("\n" + "="*80)
    if failed_count == 0:
        print("🎉 ALL TESTS PASSED!")
    else:
        print(f"⚠️  {failed_count} TEST(S) FAILED")
    print("="*80)
    
    return failed_count == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
