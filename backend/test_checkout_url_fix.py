"""
Test script to verify the checkout URL fix in template_trigger_service.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.template_trigger_service import TemplateTriggerService

class MockEventRecord:
    def __init__(self, event_type, payload):
        self.event_type = event_type
        self.payload = payload

class MockCustomer:
    def __init__(self, first_name="Test"):
        self.first_name = first_name

async def test_cart_recovery_url_scenarios():
    """Test different scenarios for cart recovery URL extraction"""
    
    service = TemplateTriggerService()
    customer = MockCustomer()
    
    print("=" * 80)
    print("TEST: Cart Recovery URL Generation")
    print("=" * 80)
    
    # Scenario 1: checkout_url in payload (from variable builder)
    print("\n[Scenario 1] checkout_url in payload")
    event1 = MockEventRecord("cart_updated", {
        "checkout_url": "https://yona-prod.myshopify.com/checkouts/cn/TOKEN123?key=KEY456",
        "cart_items": [{"title": "Test Product", "price": 100, "quantity": 1}]
    })
    result1 = await service._extract_event_data(event1, customer)
    expected1 = "https://yona-prod.myshopify.com/checkouts/cn/TOKEN123?key=KEY456"
    actual1 = result1.get("cart_recovery_url", "")
    status1 = "✅ PASS" if actual1 == expected1 else "❌ FAIL"
    print(f"  Expected: {expected1}")
    print(f"  Actual:   {actual1}")
    print(f"  Status:   {status1}")
    
    # Scenario 2: cart_token fallback
    print("\n[Scenario 2] cart_token fallback")
    event2 = MockEventRecord("cart_updated", {
        "cart_token": "hWNAaeiD1Gi7YOsunydXkefp?key=91a29fd3460e204c83ae3b8fbdba3957",
        "cart_items": [{"title": "Test Product", "price": 100, "quantity": 1}]
    })
    result2 = await service._extract_event_data(event2, customer)
    expected2 = "{{store_domain}}/checkouts/cn/hWNAaeiD1Gi7YOsunydXkefp?key=91a29fd3460e204c83ae3b8fbdba3957"
    actual2 = result2.get("cart_recovery_url", "")
    status2 = "✅ PASS" if actual2 == expected2 else "❌ FAIL"
    print(f"  Expected: {expected2}")
    print(f"  Actual:   {actual2}")
    print(f"  Status:   {status2}")
    
    # Scenario 3: No cart_token or checkout_url (generic fallback)
    print("\n[Scenario 3] No cart_token or checkout_url")
    event3 = MockEventRecord("cart_updated", {
        "cart_items": [{"title": "Test Product", "price": 100, "quantity": 1}]
    })
    result3 = await service._extract_event_data(event3, customer)
    expected3 = "{{store_domain}}/cart"
    actual3 = result3.get("cart_recovery_url", "")
    status3 = "✅ PASS" if actual3 == expected3 else "❌ FAIL"
    print(f"  Expected: {expected3}")
    print(f"  Actual:   {actual3}")
    print(f"  Status:   {status3}")
    
    # Scenario 4: recovery_url fallback
    print("\n[Scenario 4] recovery_url fallback")
    event4 = MockEventRecord("cart_updated", {
        "recovery_url": "https://yona-prod.myshopify.com/checkouts/recover/ABC123",
        "cart_items": [{"title": "Test Product", "price": 100, "quantity": 1}]
    })
    result4 = await service._extract_event_data(event4, customer)
    expected4 = "https://yona-prod.myshopify.com/checkouts/recover/ABC123"
    actual4 = result4.get("cart_recovery_url", "")
    status4 = "✅ PASS" if actual4 == expected4 else "❌ FAIL"
    print(f"  Expected: {expected4}")
    print(f"  Actual:   {actual4}")
    print(f"  Status:   {status4}")
    
    # Summary
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    all_pass = all([
        actual1 == expected1,
        actual2 == expected2,
        actual3 == expected3,
        actual4 == expected4
    ])
    if all_pass:
        print("✅ ALL TESTS PASSED!")
        return 0
    else:
        print("❌ SOME TESTS FAILED")
        return 1

if __name__ == "__main__":
    import asyncio
    exit_code = asyncio.run(test_cart_recovery_url_scenarios())
    sys.exit(exit_code)
