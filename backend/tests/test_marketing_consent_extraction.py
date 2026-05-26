#!/usr/bin/env python3
"""Test script for marketing consent extraction from Shopify API response"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def test_extract_marketing_consent_from_shopify_api():
    """Test extracting marketing consent from Shopify Admin API format"""
    print("\n=== Test: Extract from Shopify Admin API format ===")
    
    from app.services.event_processor import EventProcessor
    
    processor = EventProcessor(None)
    
    # Test 1: Subscribed email consent
    shopify_api_data = {
        'email': 'test@example.com',
        'first_name': 'Test',
        'email_marketing_consent': {
            'state': 'subscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        },
        'sms_marketing_consent': None
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(shopify_api_data)
    assert email_opt_in == True, f"Expected True for subscribed, got {email_opt_in}"
    assert sms_opt_in == False, f"Expected False for None SMS, got {sms_opt_in}"
    print("✅ Subscribed email consent extracted correctly")
    
    # Test 2: Unsubscribed email consent
    shopify_api_data = {
        'email': 'test@example.com',
        'email_marketing_consent': {
            'state': 'unsubscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        }
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(shopify_api_data)
    assert email_opt_in == False, f"Expected False for unsubscribed, got {email_opt_in}"
    print("✅ Unsubscribed email consent extracted correctly")
    
    # Test 3: Subscribed SMS consent
    shopify_api_data = {
        'email': 'test@example.com',
        'email_marketing_consent': None,
        'sms_marketing_consent': {
            'state': 'subscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        }
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(shopify_api_data)
    assert email_opt_in == False, f"Expected False for None email, got {email_opt_in}"
    assert sms_opt_in == True, f"Expected True for subscribed SMS, got {sms_opt_in}"
    print("✅ Subscribed SMS consent extracted correctly")
    
    # Test 4: Both subscribed
    shopify_api_data = {
        'email': 'test@example.com',
        'email_marketing_consent': {
            'state': 'subscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        },
        'sms_marketing_consent': {
            'state': 'subscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        }
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(shopify_api_data)
    assert email_opt_in == True, f"Expected True for subscribed email, got {email_opt_in}"
    assert sms_opt_in == True, f"Expected True for subscribed SMS, got {sms_opt_in}"
    print("✅ Both consents extracted correctly")
    
    return True


def test_extract_marketing_consent_from_webhook():
    """Test extracting marketing consent from webhook payload format (backward compatibility)"""
    print("\n=== Test: Extract from webhook payload format ===")
    
    from app.services.event_processor import EventProcessor
    
    processor = EventProcessor(None)
    
    # Test 1: accepts_marketing = True
    webhook_data = {
        'email': 'test@example.com',
        'first_name': 'Test',
        'accepts_marketing': True,
        'accepts_sms_marketing': False
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(webhook_data)
    assert email_opt_in == True, f"Expected True for accepts_marketing=True, got {email_opt_in}"
    assert sms_opt_in == False, f"Expected False for accepts_sms_marketing=False, got {sms_opt_in}"
    print("✅ Webhook format (True) extracted correctly")
    
    # Test 2: accepts_marketing = False
    webhook_data = {
        'email': 'test@example.com',
        'accepts_marketing': False,
        'accepts_sms_marketing': True
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(webhook_data)
    assert email_opt_in == False, f"Expected False for accepts_marketing=False, got {email_opt_in}"
    assert sms_opt_in == True, f"Expected True for accepts_sms_marketing=True, got {sms_opt_in}"
    print("✅ Webhook format (False) extracted correctly")
    
    return True


def test_extract_marketing_consent_priority():
    """Test that email_marketing_consent takes priority over accepts_marketing"""
    print("\n=== Test: Priority - Admin API over webhook format ===")
    
    from app.services.event_processor import EventProcessor
    
    processor = EventProcessor(None)
    
    # When both present, email_marketing_consent should take priority
    mixed_data = {
        'email': 'test@example.com',
        'email_marketing_consent': {
            'state': 'subscribed',  # This should be used
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        },
        'accepts_marketing': False  # This should be ignored
    }
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(mixed_data)
    assert email_opt_in == True, f"Expected True (from email_marketing_consent), got {email_opt_in}"
    print("✅ email_marketing_consent takes priority over accepts_marketing")
    
    return True


def test_extract_marketing_consent_real_response():
    """Test with the actual Shopify API response from the logs"""
    print("\n=== Test: Real Shopify API response ===")
    
    from app.services.event_processor import EventProcessor
    
    processor = EventProcessor(None)
    
    # This is the actual response from the logs
    real_response = {
        'id': 10230848192800,
        'created_at': '2026-03-18T01:55:54-04:00',
        'updated_at': '2026-04-05T23:49:03-04:00',
        'first_name': 'steven',
        'last_name': 'xie',
        'orders_count': 0,
        'state': 'disabled',
        'total_spent': '0.00',
        'last_order_id': None,
        'note': None,
        'verified_email': True,
        'multipass_identifier': None,
        'tax_exempt': False,
        'tags': '',
        'last_order_name': None,
        'email': 'yongxie398@gmail.com',
        'phone': None,
        'currency': 'USD',
        'addresses': [],
        'tax_exemptions': [],
        'email_marketing_consent': {
            'state': 'subscribed',
            'opt_in_level': 'single_opt_in',
            'consent_updated_at': '2026-03-18T06:55:01-04:00'
        },
        'sms_marketing_consent': None,
        'admin_graphql_api_id': 'gid://shopify/Customer/10230848192800',
        'default_address': {}
    }
    
    email_opt_in, sms_opt_in = processor._extract_marketing_consent(real_response)
    assert email_opt_in == True, f"Expected True for 'subscribed', got {email_opt_in}"
    assert sms_opt_in == False, f"Expected False for None SMS, got {sms_opt_in}"
    print("✅ Real Shopify API response processed correctly")
    print(f"   email_opt_in: {email_opt_in}")
    print(f"   sms_opt_in: {sms_opt_in}")
    
    return True


def run_all_tests():
    """Run all tests"""
    print("=" * 60)
    print("Marketing Consent Extraction Tests")
    print("=" * 60)
    
    tests = [
        ("Shopify Admin API format", test_extract_marketing_consent_from_shopify_api),
        ("Webhook payload format", test_extract_marketing_consent_from_webhook),
        ("Priority - Admin API over webhook", test_extract_marketing_consent_priority),
        ("Real Shopify API response", test_extract_marketing_consent_real_response),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            result = test_func()
            results.append((name, result))
        except Exception as e:
            print(f"❌ {name} test crashed: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print("\n⚠️ Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
