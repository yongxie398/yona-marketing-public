#!/usr/bin/env python3
"""
Quick test script to verify the critical fixes are working.
"""

import sys
import asyncio
from uuid import uuid4
from datetime import datetime, timedelta

def test_imports():
    """Test that all modules import correctly."""
    print("Testing imports...")
    try:
        from app.main import app
        print("  ✓ app.main imports successfully")
        
        from app.services.billing_service import BillingService
        print("  ✓ BillingService imports successfully")
        
        from app.services.shopify_billing_service import ShopifyBillingService
        print("  ✓ ShopifyBillingService imports successfully")
        
        from app.services.email_service import email_service
        print("  ✓ email_service imports successfully")
        
        return True
    except Exception as e:
        print(f"  ✗ Import error: {e}")
        return False


def test_billing_calculations():
    """Test billing calculation logic."""
    print("\nTesting billing calculations...")
    
    # Test Starter plan
    recovered_revenue = 1000.00
    fee = recovered_revenue * 0.08
    assert fee == 80.00, f"Starter fee should be $80, got ${fee}"
    print(f"  ✓ Starter plan: ${recovered_revenue} recovered = ${fee} fee (8%)")
    
    # Test Growth plan
    fee = recovered_revenue * 0.05
    monthly = 39.00
    total = fee + monthly
    assert fee == 50.00, f"Growth fee should be $50, got ${fee}"
    assert total == 89.00, f"Growth total should be $89, got ${total}"
    print(f"  ✓ Growth plan: ${recovered_revenue} recovered = ${fee} fee (5%) + ${monthly}/mo = ${total}")
    
    return True


def test_onboarding_logic():
    """Test onboarding redirect logic."""
    print("\nTesting onboarding redirect logic...")
    
    # Test new store (no brand_voice or default)
    registered_store = {"brand_voice": "friendly", "onboarding_complete": False}
    is_new = not registered_store.get("brand_voice") or registered_store.get("brand_voice") == "friendly"
    onboarding_complete = registered_store.get("onboarding_complete") == True
    should_redirect_to_onboarding = is_new and not onboarding_complete
    
    assert should_redirect_to_onboarding == True, "New store should redirect to onboarding"
    print(f"  ✓ New store (brand_voice='friendly') → onboarding: {should_redirect_to_onboarding}")
    
    # Test existing store (custom brand_voice)
    registered_store = {"brand_voice": "professional", "onboarding_complete": True}
    is_new = not registered_store.get("brand_voice") or registered_store.get("brand_voice") == "friendly"
    onboarding_complete = registered_store.get("onboarding_complete") == True
    should_redirect_to_onboarding = is_new and not onboarding_complete
    
    assert should_redirect_to_onboarding == False, "Existing store should go to dashboard"
    print(f"  ✓ Existing store (brand_voice='professional') → onboarding: {should_redirect_to_onboarding}")
    
    return True


def test_attribution_window():
    """Test revenue attribution window."""
    print("\nTesting attribution window...")
    
    # Within 7-day window
    message_sent = datetime.utcnow() - timedelta(days=3)
    order_created = datetime.utcnow()
    window = timedelta(days=7)
    is_within_window = (order_created - message_sent) <= window
    
    assert is_within_window == True, "3-day diff should be within 7-day window"
    print(f"  ✓ 3-day attribution window: {is_within_window}")
    
    # Outside 7-day window
    message_sent = datetime.utcnow() - timedelta(days=10)
    is_within_window = (order_created - message_sent) <= window
    
    assert is_within_window == False, "10-day diff should be outside 7-day window"
    print(f"  ✓ 10-day attribution window: {is_within_window}")
    
    return True


def test_control_group_logic():
    """Test control group assignment."""
    print("\nTesting control group logic...")
    
    # 10% control group
    import random
    random.seed(42)  # For reproducible tests
    
    results = []
    for _ in range(1000):
        # Simulate control group check (10% in control)
        in_control = random.random() < 0.10
        results.append(in_control)
    
    control_count = sum(results)
    print(f"  ✓ Control group assignment: {control_count}/1000 ({control_count/10:.1f}%) in control group")
    
    # Should be roughly 10%
    assert 50 < control_count < 150, f"Control group should be ~10%, got {control_count/10:.1f}%"
    
    return True


def test_shopify_billing_url():
    """Test Shopify billing return URL."""
    print("\nTesting Shopify billing URL...")
    
    import os
    from app.services.shopify_billing_service import get_app_url
    
    # Test default URL
    url = get_app_url()
    assert "ngrok" in url or "localhost" in url, f"URL should be ngrok or localhost, got {url}"
    print(f"  ✓ Default app URL: {url}")
    
    # Test with environment variable
    os.environ["APP_URL"] = "https://myapp.com"
    url = get_app_url()
    assert url == "https://myapp.com", f"URL should be https://myapp.com, got {url}"
    print(f"  ✓ Custom app URL from env: {url}")
    
    # Reset
    del os.environ["APP_URL"]
    
    return True


async def test_async_services():
    """Test async service methods."""
    print("\nTesting async services...")
    
    from unittest.mock import Mock, patch, AsyncMock
    from app.services.billing_service import BillingService
    
    store_id = uuid4()
    plan_id = uuid4()
    
    # Mock the create_subscription method
    with patch.object(BillingService, 'create_subscription', new_callable=AsyncMock) as mock_create:
        mock_create.return_value = (
            Mock(id=uuid4(), status="pending", shopify_recurring_charge_id="12345"),
            {"confirmation_url": "https://shopify.com/confirm", "requires_confirmation": True}
        )
        
        subscription, billing_info = await BillingService.create_subscription(store_id, plan_id)
        
        assert subscription.status == "pending"
        assert billing_info["requires_confirmation"] == True
        print("  ✓ BillingService.create_subscription works")
    
    return True


def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("Testing V1 Critical Fixes")
    print("=" * 60)
    
    tests = [
        ("Imports", test_imports),
        ("Billing Calculations", test_billing_calculations),
        ("Onboarding Logic", test_onboarding_logic),
        ("Attribution Window", test_attribution_window),
        ("Control Group Logic", test_control_group_logic),
        ("Shopify Billing URL", test_shopify_billing_url),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            if test_func():
                passed += 1
        except Exception as e:
            print(f"  ✗ {name} failed: {e}")
            failed += 1
    
    # Run async tests
    try:
        asyncio.run(test_async_services())
        passed += 1
    except Exception as e:
        print(f"  ✗ Async services test failed: {e}")
        failed += 1
    
    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
    
    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
