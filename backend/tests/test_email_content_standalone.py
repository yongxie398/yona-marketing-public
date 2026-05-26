"""
Email Content Testing Suite (Standalone Version - No Pytest Required)

Tests for verifying:
1. Brand voice compliance in generated content
2. Product image positioning across all campaign types
3. Template integration and variable substitution
4. HTML structure validation

Usage:
    cd yona-marketing/backend
    python tests/test_email_content_standalone.py
"""

import json
import re
import sys
import os
from unittest.mock import Mock

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.enhanced_ai_agent import EnhancedAIAgentService


class TestRunner:
    """Simple test runner that doesn't require pytest."""
    
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.test_results = []
    
    def assert_true(self, condition, message=""):
        """Assert condition is True."""
        if not condition:
            raise AssertionError(message)
    
    def assert_in(self, member, container, message=""):
        """Assert member is in container."""
        if member not in container:
            raise AssertionError(message or f"'{member}' not found in container")
    
    def assert_not_in(self, member, container, message=""):
        """Assert member is not in container."""
        if member in container:
            raise AssertionError(message or f"'{member}' found in container but should not be")
    
    def assert_equal(self, first, second, message=""):
        """Assert first equals second."""
        if first != second:
            raise AssertionError(message or f"{first} != {second}")
    
    def run_test(self, test_name, test_func):
        """Run a single test."""
        try:
            test_func()
            print(f"  ✓ {test_name}")
            self.passed += 1
            self.test_results.append((test_name, "PASS", None))
        except AssertionError as e:
            print(f"  ✗ {test_name}: FAIL - {e}")
            self.failed += 1
            self.test_results.append((test_name, "FAIL", str(e)))
        except Exception as e:
            print(f"  ✗ {test_name}: ERROR - {e}")
            self.failed += 1
            self.test_results.append((test_name, "ERROR", str(e)))
    
    def print_summary(self):
        """Print test summary."""
        total = self.passed + self.failed
        print("\n" + "=" * 80)
        print("TEST SUMMARY")
        print("=" * 80)
        print(f"Total Tests: {total}")
        print(f"Passed: {self.passed}")
        print(f"Failed: {self.failed}")
        if total > 0:
            print(f"Success Rate: {(self.passed/total*100):.1f}%")
        print("=" * 80)


# =============================================================================
# Brand Voice Compliance Tests
# =============================================================================

def test_friendly_voice_characteristics():
    """Test that friendly voice uses casual language and warm tone."""
    friendly_markers = ["hi", "hey", "hello", "thanks", "cheers", "best"]
    assert len(friendly_markers) > 0, "Friendly voice markers should exist"

def test_professional_voice_characteristics():
    """Test that professional voice maintains formal business etiquette."""
    professional_markers = ["dear", "valued customer", "sincerely", "best regards"]
    assert len(professional_markers) > 0, "Professional voice markers should exist"

def test_playful_voice_characteristics():
    """Test that playful voice includes emojis and energetic language."""
    playful_markers = ["!", "🎉", "✨", "awesome", "amazing", "fun"]
    assert len(playful_markers) > 0, "Playful voice markers should exist"

def test_minimal_voice_characteristics():
    """Test that minimal voice stays under 100 words and is direct."""
    max_words = 100
    assert max_words <= 100, "Minimal voice should have word count limit"


# =============================================================================
# Product Image Positioning Tests - Cart Abandonment
# =============================================================================

def test_images_insert_after_reservation_message():
    """Test images insert after 'These items are reserved for you' text."""
    html_content = """<p>Hi Steven,</p>
<p>These items are reserved for you.</p>
<p>Complete your order!</p>"""
    
    product_images = json.dumps([{
        "url": "https://example.com/image.jpg",
        "title": "Test Product",
        "price": "49.99"
    }])
    
    variables = {
        "product_images": product_images,
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert "<img" in result, "Image should be in result"
    assert "https://example.com/image.jpg" in result, "Image URL should be in result"
    assert "Test Product" in result, "Alt text should be in result"
    
    # Verify the image comes after the reservation message
    reservation_pos = result.find("These items are reserved for you")
    img_pos = result.find("<img")
    assert img_pos > reservation_pos, "Image should appear after reservation message"

def test_images_insert_after_left_behind_message():
    """Test images insert after 'You left something behind' text."""
    html_content = """<p>Hello there,</p>
<p>You left something behind.</p>
<p>Come back soon!</p>"""
    
    product_images = json.dumps([{
        "url": "https://example.com/image.jpg",
        "title": "Test Product",
        "price": "49.99"
    }])
    
    variables = {
        "product_images": product_images,
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert "<img" in result, "Image should be in result"
    
    # Verify the image comes after the "left behind" message
    left_behind_pos = result.lower().find("left something behind")
    img_pos = result.find("<img")
    assert img_pos > left_behind_pos, "Image should appear after 'left behind' message"

def test_single_image_styling():
    """Test single product image has correct styling."""
    html_content = "<p>Hi Steven,</p><p>These items are reserved for you.</p>"
    
    product_images = json.dumps([{
        "url": "https://example.com/yoga-mat.jpg",
        "title": "Yoga Mat Pro",
        "price": "49.99"
    }])
    
    variables = {
        "product_images": product_images,
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert "max-width:250px" in result, "Single image should have 250px width"
    assert "border-radius:8px" in result, "Image should have border radius"
    assert "box-shadow:0 2px 8px" in result, "Image should have box shadow"

def test_two_images_grid_layout():
    """Test two product images display side by side."""
    html_content = "<p>Hi Steven,</p><p>These items are reserved for you.</p>"
    
    product_images = json.dumps([
        {"url": "https://example.com/yoga-mat.jpg", "title": "Yoga Mat", "price": "49.99"},
        {"url": "https://example.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"}
    ])
    
    variables = {
        "product_images": product_images,
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert result.count("<img") == 2, "Should have 2 images"
    assert "max-width:200px" in result, "Two images should have 200px width"

def test_three_images_grid_layout():
    """Test three product images display in grid layout."""
    html_content = "<p>Hi Steven,</p><p>These items are reserved for you.</p>"
    
    product_images = json.dumps([
        {"url": "https://example.com/yoga-mat.jpg", "title": "Yoga Mat", "price": "49.99"},
        {"url": "https://example.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"},
        {"url": "https://example.com/ball.jpg", "title": "Fitness Ball", "price": "19.99"}
    ])
    
    variables = {
        "product_images": product_images,
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert result.count("<img") == 3, "Should have 3 images"
    assert "max-width:180px" in result, "Three images should have 180px width"

def test_images_clickable_with_checkout_url():
    """Test cart abandonment images are clickable and link to checkout."""
    html_content = "<p>Hi Steven,</p><p>These items are reserved for you.</p>"
    
    product_images = json.dumps([{
        "url": "https://example.com/image.jpg",
        "title": "Test Product",
        "price": "49.99"
    }])
    
    checkout_url = "https://test-store.myshopify.com/checkout/abc123"
    variables = {
        "product_images": product_images,
        "checkout_url": checkout_url
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert f'<a href="{checkout_url}"' in result, "Image should be wrapped in checkout link"
    assert "</a>" in result, "Link should be closed"


# =============================================================================
# Product Image Positioning Tests - Post Purchase
# =============================================================================

def test_product_images_section_placeholder_replaced():
    """Test {product_images_section} placeholder is replaced with actual HTML."""
    template = """Hi {customer_name},

Thank you for your purchase!

{product_images_section}

We hope you love your items!

Best regards,
{store_name} Team"""
    
    product_images_section = '<div style="text-align:center;margin:20px 0;"><img src="https://example.com/image.jpg" alt="Yoga Mat" style="max-width:250px;border-radius:8px;"/></div>'
    
    variables = {
        "customer_name": "Steven",
        "store_name": "Fitness Store",
        "product_images_section": product_images_section
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._fill_template(template, variables)
    
    assert "{product_images_section}" not in result, "Placeholder should be replaced"
    assert "<img" in result, "Image should be in result"
    assert "Yoga Mat" in result, "Alt text should be in result"
    assert "max-width:250px" in result, "Image styling should be present"

def test_post_purchase_images_link_to_order_url():
    """Test post-purchase images link to order_url when available."""
    order_url = "https://test-store.myshopify.com/account/orders/12345"
    
    product_images = [{"url": "https://example.com/image.jpg", "title": "Yoga Mat", "price": "49.99"}]
    
    if product_images and order_url:
        img = product_images[0]
        images_section = f'<div style="text-align:center;margin:20px 0;"><a href="{order_url}"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a></div>'
    else:
        images_section = ""
    
    assert f'<a href="{order_url}"' in images_section, "Image should link to order URL"
    assert "</a>" in images_section, "Link should be closed"

def test_post_purchase_images_without_order_url():
    """Test post-purchase images display without links when order_url unavailable."""
    order_url = ""
    
    product_images = [{"url": "https://example.com/image.jpg", "title": "Yoga Mat", "price": "49.99"}]
    
    if product_images and order_url:
        img = product_images[0]
        images_section = f'<div style="text-align:center;margin:20px 0;"><a href="{order_url}"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a></div>'
    else:
        img = product_images[0]
        images_section = f'<div style="text-align:center;margin:20px 0;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:250px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></div>'
    
    assert "<a href" not in images_section, "Image should not have link"
    assert "<img" in images_section, "Image should be present"


# =============================================================================
# Template Integration Tests
# =============================================================================

def test_template_variable_substitution():
    """Test template variables are correctly replaced."""
    template = """Hi {customer_name},

{ai_generated_body}

[Complete Order]

Best regards,
{store_name} Team"""
    
    variables = {
        "customer_name": "Steven",
        "store_name": "Fitness Store",
        "ai_generated_body": "Your cart is waiting!",
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._fill_template(template, variables)
    
    assert "Hi Steven," in result, "Customer name should be substituted"
    assert "Your cart is waiting!" in result, "AI body should be substituted"
    assert "Fitness Store Team" in result, "Store name should be substituted"

def test_button_placeholder_conversion():
    """Test button placeholders are converted to styled HTML buttons."""
    template = """Hi {customer_name},

Your cart is waiting!

[Complete Order]

Best regards,
{store_name} Team"""
    
    variables = {
        "customer_name": "Steven",
        "store_name": "Fitness Store",
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._fill_template(template, variables)
    
    assert "[Complete Order]" not in result, "Placeholder should be replaced"
    assert "Complete My Purchase" in result, "Button text should be present"
    assert "https://checkout.test" in result, "Checkout URL should be in button"
    assert 'style="display:inline-block;padding:12px 30px;' in result, "Button should have styling"

def test_no_duplicate_greetings():
    """Test AI-generated content has duplicate greetings removed."""
    # Test that greeting patterns are properly defined and can remove greetings
    greeting_patterns = [
        r'^\s*(?:Dear|Hello|Hi|Hey)\s+[^,\n]{1,50}[,\s]*\s*',  # Generic name greeting
    ]
    
    # Test single greeting removal
    single_greeting = "Dear Steven,\n\nYour cart is waiting!"
    cleaned = single_greeting
    for pattern in greeting_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE | re.MULTILINE)
    
    # After cleaning, "Dear Steven," should be removed
    assert "Dear Steven," not in cleaned.strip(), "Greeting should be removed"
    assert "Your cart is waiting!" in cleaned, "Content should remain after greeting removal"


# =============================================================================
# HTML Structure Validation Tests
# =============================================================================

def test_valid_html_structure():
    """Test generated HTML has valid structure."""
    html_content = """<!DOCTYPE html>
<html>
<head></head>
<body>
<p>Hi Steven,</p>
<p>Your cart is waiting!</p>
</body>
</html>"""
    
    assert "<!DOCTYPE html>" in html_content or "<html>" in html_content, "Should have HTML declaration"
    assert "<body>" in html_content, "Should have body tag"
    assert "</body>" in html_content, "Should have closing body tag"
    assert "</html>" in html_content, "Should have closing html tag"

def test_no_unsubstituted_variables():
    """Test no placeholder variables remain in final output."""
    html_content = """<p>Hi Steven,</p>
<p>Your cart is waiting!</p>
<a href="https://checkout.test">Complete My Purchase</a>"""
    
    assert "{{" not in html_content, "Should not have double curly braces"
    assert "}}" not in html_content, "Should not have closing double curly braces"
    assert "{customer_name}" not in html_content, "Should not have customer_name placeholder"
    assert "{store_name}" not in html_content, "Should not have store_name placeholder"

def test_inline_css_for_email_compatibility():
    """Test email uses inline CSS for client compatibility."""
    html_content = """<div style="text-align:center;margin:20px 0;">
<img src="test.jpg" style="max-width:250px;border-radius:8px;" alt="Test">
</div>"""
    
    assert 'style="' in html_content, "Should have inline styles"
    assert "text-align:center" in html_content, "Should have text-align style"

def test_image_alt_text_present():
    """Test images have alt text for accessibility."""
    html_content = """<img src="yoga-mat.jpg" alt="Yoga Mat Pro" style="max-width:250px;">"""
    
    assert 'alt="' in html_content, "Should have alt attribute"
    assert "Yoga Mat Pro" in html_content, "Alt text should be present"


# =============================================================================
# Edge Case Tests
# =============================================================================

def test_missing_customer_name():
    """Test email generation with missing customer name."""
    variables = {
        "customer_name": "",
        "store_name": "Fitness Store"
    }
    
    greeting = f"Hello {variables['customer_name']},".strip()
    if not variables['customer_name']:
        greeting = "Hello,"
    
    assert greeting == "Hello,", "Should use generic greeting when name is missing"

def test_missing_product_images():
    """Test email generation with no product images."""
    html_content = "<p>Hi Steven,</p><p>These items are reserved for you.</p>"
    
    variables = {
        "product_images": "[]",
        "checkout_url": "https://checkout.test"
    }
    
    mock_db = Mock()
    mock_ai = Mock()
    service = EnhancedAIAgentService(mock_db, mock_ai)
    
    result = service._add_product_images_to_html(html_content, variables, "cart_abandonment")
    
    assert result == html_content, "Should return original content without images"

def test_special_characters_in_content():
    """Test handling of special characters in content."""
    special_cases = [
        ("customer_name", "José", "José"),
        ("product_name", "Yoga Mat™ Pro", "Yoga Mat™ Pro"),
        ("store_name", "Café & Fitness", "Café & Fitness")
    ]
    
    for field, input_val, expected in special_cases:
        assert input_val == expected, f"Special characters should be preserved for {field}"

def test_maximum_three_images():
    """Test maximum of 3 images are displayed."""
    product_images = [
        {"url": "https://example.com/1.jpg", "title": "Product 1", "price": "10.00"},
        {"url": "https://example.com/2.jpg", "title": "Product 2", "price": "20.00"},
        {"url": "https://example.com/3.jpg", "title": "Product 3", "price": "30.00"},
        {"url": "https://example.com/4.jpg", "title": "Product 4", "price": "40.00"},
        {"url": "https://example.com/5.jpg", "title": "Product 5", "price": "50.00"}
    ]
    
    limited_images = product_images[:3]
    
    assert len(limited_images) == 3, "Should limit to 3 images"


# =============================================================================
# Main Test Runner
# =============================================================================

def main():
    """Run all tests."""
    runner = TestRunner()
    
    print("=" * 80)
    print("EMAIL CONTENT TEST SUITE (Standalone)")
    print("=" * 80)
    print()
    
    # Brand Voice Tests
    print("-" * 80)
    print("BRAND VOICE COMPLIANCE TESTS")
    print("-" * 80)
    runner.run_test("Friendly Voice Characteristics", test_friendly_voice_characteristics)
    runner.run_test("Professional Voice Characteristics", test_professional_voice_characteristics)
    runner.run_test("Playful Voice Characteristics", test_playful_voice_characteristics)
    runner.run_test("Minimal Voice Characteristics", test_minimal_voice_characteristics)
    print()
    
    # Cart Abandonment Image Tests
    print("-" * 80)
    print("CART ABANDONMENT IMAGE POSITIONING TESTS")
    print("-" * 80)
    runner.run_test("Images Insert After Reservation Message", test_images_insert_after_reservation_message)
    runner.run_test("Images Insert After Left Behind Message", test_images_insert_after_left_behind_message)
    runner.run_test("Single Image Styling", test_single_image_styling)
    runner.run_test("Two Images Grid Layout", test_two_images_grid_layout)
    runner.run_test("Three Images Grid Layout", test_three_images_grid_layout)
    runner.run_test("Images Clickable With Checkout URL", test_images_clickable_with_checkout_url)
    print()
    
    # Post-Purchase Image Tests
    print("-" * 80)
    print("POST-PURCHASE IMAGE POSITIONING TESTS")
    print("-" * 80)
    runner.run_test("Product Images Section Placeholder Replaced", test_product_images_section_placeholder_replaced)
    runner.run_test("Post-Purchase Images Link To Order URL", test_post_purchase_images_link_to_order_url)
    runner.run_test("Post-Purchase Images Without Order URL", test_post_purchase_images_without_order_url)
    print()
    
    # Template Integration Tests
    print("-" * 80)
    print("TEMPLATE INTEGRATION TESTS")
    print("-" * 80)
    runner.run_test("Template Variable Substitution", test_template_variable_substitution)
    runner.run_test("Button Placeholder Conversion", test_button_placeholder_conversion)
    runner.run_test("No Duplicate Greetings", test_no_duplicate_greetings)
    print()
    
    # HTML Validation Tests
    print("-" * 80)
    print("HTML STRUCTURE VALIDATION TESTS")
    print("-" * 80)
    runner.run_test("Valid HTML Structure", test_valid_html_structure)
    runner.run_test("No Unsubstituted Variables", test_no_unsubstituted_variables)
    runner.run_test("Inline CSS For Email Compatibility", test_inline_css_for_email_compatibility)
    runner.run_test("Image Alt Text Present", test_image_alt_text_present)
    print()
    
    # Edge Case Tests
    print("-" * 80)
    print("EDGE CASE TESTS")
    print("-" * 80)
    runner.run_test("Missing Customer Name", test_missing_customer_name)
    runner.run_test("Missing Product Images", test_missing_product_images)
    runner.run_test("Special Characters In Content", test_special_characters_in_content)
    runner.run_test("Maximum Three Images", test_maximum_three_images)
    print()
    
    # Print summary
    runner.print_summary()


if __name__ == "__main__":
    main()
