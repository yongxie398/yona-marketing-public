#!/usr/bin/env python3
"""
Test Suite for PayloadNormalizer

Tests the normalization of Shopify event payloads from different sources
(webhook vs storefront) for cart/checkout/browse abandonment campaigns.

Usage:
    cd yona-marketing/backend
    python tests/test_payload_normalizer.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.payload_normalizer import PayloadNormalizer


class PayloadNormalizerTester:
    """Test suite for PayloadNormalizer."""
    
    def __init__(self):
        self.test_results = []
        
    def log(self, message, level="INFO"):
        """Log test message."""
        prefix = {"INFO": "  ℹ️", "PASS": "  ✅", "FAIL": "  ❌", "WARN": "  ⚠️"}.get(level, "  •")
        print(f"{prefix} {message}")
        
    def record_result(self, test_name, passed, details=""):
        """Record test result."""
        self.test_results.append({
            "test": test_name,
            "passed": passed,
            "details": details
        })
        status = "PASS" if passed else "FAIL"
        self.log(f"{test_name}: {status}", status)
        if details:
            self.log(f"  Details: {details}", "INFO")
    
    # ==================== TEST: get_line_items ====================
    
    def test_get_line_items_webhook(self):
        """Test line_items extraction from webhook format."""
        print("\n" + "="*80)
        print("TEST: get_line_items - Webhook Format")
        print("="*80)
        
        payload = {
            "line_items": [
                {"title": "Yoga Mat", "price": "29.99", "quantity": 1},
                {"title": "Bottle", "price": "15.00", "quantity": 2}
            ]
        }
        
        line_items = PayloadNormalizer.get_line_items(payload)
        
        if len(line_items) == 2 and line_items[0]["title"] == "Yoga Mat":
            self.record_result("Webhook line_items", True)
        else:
            self.record_result("Webhook line_items", False, f"Got {len(line_items)} items")
    
    def test_get_line_items_storefront(self):
        """Test line_items extraction from storefront format."""
        print("\n" + "="*80)
        print("TEST: get_line_items - Storefront Format (items)")
        print("="*80)
        
        payload = {
            "items": [
                {"title": "Yoga Mat", "price": "29.99", "quantity": 1},
                {"title": "Bottle", "price": "15.00", "quantity": 2}
            ]
        }
        
        line_items = PayloadNormalizer.get_line_items(payload)
        
        if len(line_items) == 2 and line_items[0]["title"] == "Yoga Mat":
            self.record_result("Storefront items", True)
        else:
            self.record_result("Storefront items", False, f"Got {len(line_items)} items")
    
    def test_get_line_items_nested_cart(self):
        """Test line_items extraction from nested cart format."""
        print("\n" + "="*80)
        print("TEST: get_line_items - Nested Cart Format")
        print("="*80)
        
        payload = {
            "cart": {
                "line_items": [
                    {"title": "Yoga Mat", "price": "29.99", "quantity": 1}
                ]
            }
        }
        
        line_items = PayloadNormalizer.get_line_items(payload)
        
        if len(line_items) == 1 and line_items[0]["title"] == "Yoga Mat":
            self.record_result("Nested cart line_items", True)
        else:
            self.record_result("Nested cart line_items", False, f"Got {len(line_items)} items")
    
    def test_get_line_items_empty(self):
        """Test line_items extraction with empty payload."""
        print("\n" + "="*80)
        print("TEST: get_line_items - Empty Payload")
        print("="*80)
        
        line_items = PayloadNormalizer.get_line_items({})
        
        if len(line_items) == 0:
            self.record_result("Empty payload line_items", True)
        else:
            self.record_result("Empty payload line_items", False, f"Got {len(line_items)} items")
    
    # ==================== TEST: get_cart_token ====================
    
    def test_get_cart_token_webhook(self):
        """Test cart token extraction from webhook format."""
        print("\n" + "="*80)
        print("TEST: get_cart_token - Webhook Format")
        print("="*80)
        
        payload = {"token": "abc123xyz"}
        token = PayloadNormalizer.get_cart_token(payload)
        
        if token == "abc123xyz":
            self.record_result("Webhook token", True)
        else:
            self.record_result("Webhook token", False, f"Got '{token}'")
    
    def test_get_cart_token_storefront(self):
        """Test cart token extraction from storefront format."""
        print("\n" + "="*80)
        print("TEST: get_cart_token - Storefront Format (cart_token)")
        print("="*80)
        
        payload = {"cart_token": "abc123xyz"}
        token = PayloadNormalizer.get_cart_token(payload)
        
        if token == "abc123xyz":
            self.record_result("Storefront cart_token", True)
        else:
            self.record_result("Storefront cart_token", False, f"Got '{token}'")
    
    def test_get_cart_token_nested_cart(self):
        """Test cart token extraction from nested cart format."""
        print("\n" + "="*80)
        print("TEST: get_cart_token - Nested Cart Format")
        print("="*80)
        
        payload = {"cart": {"token": "abc123xyz"}}
        token = PayloadNormalizer.get_cart_token(payload)
        
        if token == "abc123xyz":
            self.record_result("Nested cart token", True)
        else:
            self.record_result("Nested cart token", False, f"Got '{token}'")
    
    # ==================== TEST: get_checkout_url ====================
    
    def test_get_checkout_url_webhook(self):
        """Test checkout URL extraction from webhook format."""
        print("\n" + "="*80)
        print("TEST: get_checkout_url - Webhook Format")
        print("="*80)
        
        payload = {"abandoned_checkout_url": "https://store.com/checkouts/abc"}
        url = PayloadNormalizer.get_checkout_url(payload)
        
        if url == "https://store.com/checkouts/abc":
            self.record_result("Webhook abandoned_checkout_url", True)
        else:
            self.record_result("Webhook abandoned_checkout_url", False, f"Got '{url}'")
    
    def test_get_checkout_url_construction(self):
        """Test checkout URL construction from domain and token."""
        print("\n" + "="*80)
        print("TEST: get_checkout_url - URL Construction")
        print("="*80)
        
        payload = {"token": "abc123"}
        url = PayloadNormalizer.get_checkout_url(payload, "store.myshopify.com", "abc123")
        
        expected = "https://store.myshopify.com/checkouts/cn/abc123"
        if url == expected:
            self.record_result("URL construction", True)
        else:
            self.record_result("URL construction", False, f"Expected '{expected}', got '{url}'")
    
    # ==================== TEST: get_customer_data ====================
    
    def test_get_customer_data_webhook(self):
        """Test customer data extraction from webhook format."""
        print("\n" + "="*80)
        print("TEST: get_customer_data - Webhook Format")
        print("="*80)
        
        payload = {
            "customer": {
                "id": 12345,
                "email": "john@example.com",
                "first_name": "John",
                "last_name": "Doe"
            }
        }
        
        customer = PayloadNormalizer.get_customer_data(payload)
        
        checks = [
            ("id", customer.get("id") == 12345),
            ("email", customer.get("email") == "john@example.com"),
            ("first_name", customer.get("first_name") == "John"),
            ("last_name", customer.get("last_name") == "Doe"),
        ]
        
        all_passed = all(passed for _, passed in checks)
        if all_passed:
            self.record_result("Webhook customer data", True)
        else:
            failed = [field for field, passed in checks if not passed]
            self.record_result("Webhook customer data", False, f"Failed: {', '.join(failed)}")
    
    def test_get_customer_data_storefront(self):
        """Test customer data extraction from storefront format."""
        print("\n" + "="*80)
        print("TEST: get_customer_data - Storefront Format")
        print("="*80)
        
        payload = {
            "customer_id": 12345,
            "email": "john@example.com",
            "first_name": "John",
            "last_name": "Doe"
        }
        
        customer = PayloadNormalizer.get_customer_data(payload)
        
        checks = [
            ("id", customer.get("id") == 12345),
            ("email", customer.get("email") == "john@example.com"),
            ("first_name", customer.get("first_name") == "John"),
        ]
        
        all_passed = all(passed for _, passed in checks)
        if all_passed:
            self.record_result("Storefront customer data", True)
        else:
            failed = [field for field, passed in checks if not passed]
            self.record_result("Storefront customer data", False, f"Failed: {', '.join(failed)}")
    
    # ==================== TEST: get_product_data ====================
    
    def test_get_product_data_webhook(self):
        """Test product data extraction from webhook format."""
        print("\n" + "="*80)
        print("TEST: get_product_data - Webhook Format")
        print("="*80)
        
        payload = {
            "product": {
                "id": 987,
                "title": "Yoga Mat",
                "price": "29.99",
                "handle": "yoga-mat",
                "image": "https://cdn.com/mat.jpg"
            }
        }
        
        product = PayloadNormalizer.get_product_data(payload)
        
        checks = [
            ("id", product.get("id") == 987),
            ("title", product.get("title") == "Yoga Mat"),
            ("price", product.get("price") == "29.99"),
            ("handle", product.get("handle") == "yoga-mat"),
            ("image", product.get("image") == "https://cdn.com/mat.jpg"),
        ]
        
        all_passed = all(passed for _, passed in checks)
        if all_passed:
            self.record_result("Webhook product data", True)
        else:
            failed = [field for field, passed in checks if not passed]
            self.record_result("Webhook product data", False, f"Failed: {', '.join(failed)}")
    
    def test_get_product_data_storefront(self):
        """Test product data extraction from storefront format."""
        print("\n" + "="*80)
        print("TEST: get_product_data - Storefront Format")
        print("="*80)
        
        payload = {
            "product_name": "Yoga Mat",
            "product_price": "29.99",
            "product_handle": "yoga-mat",
            "product_image_url": "https://cdn.com/mat.jpg"
        }
        
        product = PayloadNormalizer.get_product_data(payload)
        
        checks = [
            ("title", product.get("title") == "Yoga Mat"),
            ("price", product.get("price") == "29.99"),
            ("handle", product.get("handle") == "yoga-mat"),
            ("image", product.get("image") == "https://cdn.com/mat.jpg"),
        ]
        
        all_passed = all(passed for _, passed in checks)
        if all_passed:
            self.record_result("Storefront product data", True)
        else:
            failed = [field for field, passed in checks if not passed]
            self.record_result("Storefront product data", False, f"Failed: {', '.join(failed)}")
    
    # ==================== TEST: get_cart_value ====================
    
    def test_get_cart_value_line_items(self):
        """Test cart value calculation from line_items."""
        print("\n" + "="*80)
        print("TEST: get_cart_value - From line_items")
        print("="*80)
        
        payload = {
            "line_items": [
                {"price": "29.99", "quantity": 1},
                {"price": "15.00", "quantity": 2}  # 30.00
            ]
        }
        
        value = PayloadNormalizer.get_cart_value(payload)
        expected = 59.99
        
        if abs(value - expected) < 0.01:
            self.record_result("Cart value from line_items", True)
        else:
            self.record_result("Cart value from line_items", False, f"Expected ${expected}, got ${value}")
    
    def test_get_cart_value_total_price(self):
        """Test cart value extraction from total_price."""
        print("\n" + "="*80)
        print("TEST: get_cart_value - From total_price")
        print("="*80)
        
        payload = {"total_price": 599.99}
        value = PayloadNormalizer.get_cart_value(payload)
        
        if abs(value - 599.99) < 0.01:
            self.record_result("Cart value from total_price", True)
        else:
            self.record_result("Cart value from total_price", False, f"Expected $599.99, got ${value}")
    
    # ==================== TEST: normalize_cart_payload ====================
    
    def test_normalize_cart_payload(self):
        """Test complete cart payload normalization."""
        print("\n" + "="*80)
        print("TEST: normalize_cart_payload - Complete")
        print("="*80)
        
        payload = {
            "line_items": [{"title": "Mat", "price": "29.99", "quantity": 1}],
            "total_price": 29.99,
            "token": "abc123",
            "customer": {"email": "test@example.com"},
            "currency": "USD"
        }
        
        normalized = PayloadNormalizer.normalize_cart_payload(payload, "store.com")
        
        checks = [
            ("line_items count", len(normalized["line_items"]) == 1),
            ("total_price", normalized["total_price"] == 29.99),
            ("cart_token", normalized["cart_token"] == "abc123"),
            ("customer email", normalized["customer"].get("email") == "test@example.com"),
            ("currency", normalized["currency"] == "USD"),
        ]
        
        all_passed = all(passed for _, passed in checks)
        if all_passed:
            self.record_result("Normalize cart payload", True)
        else:
            failed = [field for field, passed in checks if not passed]
            self.record_result("Normalize cart payload", False, f"Failed: {', '.join(failed)}")
    
    # ==================== RUN ALL TESTS ====================
    
    def run_all_tests(self):
        """Execute all tests."""
        print("\n" + "🧪" * 40)
        print("PAYLOAD NORMALIZER TEST SUITE")
        print("🧪" * 40)
        
        # Line items tests
        self.test_get_line_items_webhook()
        self.test_get_line_items_storefront()
        self.test_get_line_items_nested_cart()
        self.test_get_line_items_empty()
        
        # Cart token tests
        self.test_get_cart_token_webhook()
        self.test_get_cart_token_storefront()
        self.test_get_cart_token_nested_cart()
        
        # Checkout URL tests
        self.test_get_checkout_url_webhook()
        self.test_get_checkout_url_construction()
        
        # Customer data tests
        self.test_get_customer_data_webhook()
        self.test_get_customer_data_storefront()
        
        # Product data tests
        self.test_get_product_data_webhook()
        self.test_get_product_data_storefront()
        
        # Cart value tests
        self.test_get_cart_value_line_items()
        self.test_get_cart_value_total_price()
        
        # Full normalization tests
        self.test_normalize_cart_payload()
        
        # Print Summary
        print("\n" + "="*80)
        print("TEST SUMMARY")
        print("="*80)
        
        passed = sum(1 for r in self.test_results if r["passed"])
        failed = sum(1 for r in self.test_results if not r["passed"])
        total = len(self.test_results)
        
        print(f"\nTotal Tests: {total}")
        print(f"✅ Passed: {passed}")
        print(f"❌ Failed: {failed}")
        
        if failed > 0:
            print("\nFailed Tests:")
            for result in self.test_results:
                if not result["passed"]:
                    print(f"  ❌ {result['test']}")
                    if result["details"]:
                        print(f"     Details: {result['details']}")
        
        print("\n" + "="*80)
        if failed == 0:
            print("🎉 ALL TESTS PASSED!")
        else:
            print(f"⚠️  {failed} TEST(S) FAILED")
        print("="*80)


if __name__ == "__main__":
    tester = PayloadNormalizerTester()
    tester.run_all_tests()
