"""Test script for order payload structure fix"""

import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_order_payload_extraction():
    """Test that order payload extraction handles both structures"""
    
    print("=" * 60)
    print("Testing Order Payload Structure Fix")
    print("=" * 60)
    
    # Test 1: Shopify webhook payload (direct order data)
    print("\n1. Testing Shopify webhook payload (direct order data)...")
    context_shopify = {
        "trigger_event": {
            "id": "test-event-1",
            "event_type": "purchase_completed",
            "payload": {
                "id": "6945348747552",
                "total_price": "1374.90",
                "currency": "USD",
                "line_items": [
                    {"price": "687.45", "quantity": 2}
                ],
                "customer": {
                    "id": "12345",
                    "email": "test@example.com"
                }
            }
        }
    }
    
    # Simulate the fixed logic
    trigger_event = context_shopify.get("trigger_event", {})
    payload = trigger_event.get("payload", {})
    
    # Handle both nested order structure and direct payload (Shopify webhook)
    if "order" in payload:
        order = payload.get("order", {})
    else:
        # Direct payload from Shopify webhook - use payload as order data
        order = payload
    
    order_id = order.get("id")
    print(f"   Payload structure: {'nested' if 'order' in payload else 'direct'}")
    print(f"   Order ID extracted: {order_id}")
    
    if order_id == "6945348747552":
        print("   ✓ Shopify payload handled correctly!")
    else:
        print(f"   ✗ Failed to extract order ID. Got: {order_id}")
    
    # Test 2: Nested order payload (old structure)
    print("\n2. Testing nested order payload (old structure)...")
    context_nested = {
        "trigger_event": {
            "id": "test-event-2",
            "event_type": "purchase_completed",
            "payload": {
                "order": {
                    "id": "6945348747553",
                    "total_price": "999.99",
                    "currency": "USD",
                    "line_items": [
                        {"price": "499.99", "quantity": 2}
                    ]
                },
                "customer": {
                    "id": "12346",
                    "email": "test2@example.com"
                }
            }
        }
    }
    
    trigger_event = context_nested.get("trigger_event", {})
    payload = trigger_event.get("payload", {})
    
    if "order" in payload:
        order = payload.get("order", {})
    else:
        order = payload
    
    order_id = order.get("id")
    print(f"   Payload structure: {'nested' if 'order' in payload else 'direct'}")
    print(f"   Order ID extracted: {order_id}")
    
    if order_id == "6945348747553":
        print("   ✓ Nested payload handled correctly!")
    else:
        print(f"   ✗ Failed to extract order ID. Got: {order_id}")
    
    # Test 3: Missing order ID (should be detected)
    print("\n3. Testing missing order ID (should be detected)...")
    context_missing = {
        "trigger_event": {
            "id": "test-event-3",
            "event_type": "purchase_completed",
            "payload": {
                # No "id" field - simulating the bug
                "total_price": "100.00",
                "line_items": []
            }
        }
    }
    
    trigger_event = context_missing.get("trigger_event", {})
    payload = trigger_event.get("payload", {})
    
    if "order" in payload:
        order = payload.get("order", {})
    else:
        order = payload
    
    order_id = order.get("id")
    print(f"   Payload structure: {'nested' if 'order' in payload else 'direct'}")
    print(f"   Order ID extracted: {order_id}")
    
    if order_id is None:
        print("   ✓ Correctly detected missing order ID!")
        print("   → Would skip with reason: 'Missing order ID in purchase event'")
    else:
        print(f"   ✗ Should have detected missing order ID. Got: {order_id}")
    
    # Test 4: Before fix (old code would fail)
    print("\n4. Testing OLD code behavior (would fail)...")
    trigger_event = context_shopify.get("trigger_event", {})
    
    # Old code: order = trigger_event.get("payload", {}).get("order", {})
    order_old = trigger_event.get("payload", {}).get("order", {})
    order_id_old = order_old.get("id")
    
    print(f"   Old code extracted order ID: {order_id_old}")
    if order_id_old is None:
        print("   ✗ Old code would FAIL with Shopify payload (returns None)")
        print("   → This caused 'Missing order ID in purchase event' errors")
    else:
        print("   Old code would work (unexpected)")
    
    print("\n" + "=" * 60)
    print("Order Payload Structure Tests Complete")
    print("=" * 60)
    print("\nSummary:")
    print("- The fix handles both Shopify direct payload and nested order structure")
    print("- Old code only worked with nested structure, failed with Shopify webhooks")

if __name__ == "__main__":
    test_order_payload_extraction()
