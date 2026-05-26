"""
Test script to verify checkout abandonment email improvements
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.template_trigger_service import TemplateTriggerService

def test_cart_items_html_generation():
    """Test the cart items HTML generation"""
    service = TemplateTriggerService()

    # Test with sample cart items
    cart_items = [
        {
            'name': 'The Collection Snowboard: Liquid',
            'title': 'The Collection Snowboard: Liquid',
            'price': 749.95,
            'quantity': 1,
            'image_url': 'https://cdn.shopify.com/s/files/1/1234/5678/products/snowboard.jpg',
            'variant_title': 'Size: 156cm'
        }
    ]

    html = service._generate_cart_items_html(cart_items)
    print("Generated Cart HTML:")
    print(html)
    print("\n" + "="*80 + "\n")

    # Verify HTML contains expected elements
    assert 'The Collection Snowboard: Liquid' in html, "Product name should be in HTML"
    assert '$749.95' in html, "Price should be in HTML"
    assert 'Qty: 1' in html, "Quantity should be in HTML"
    assert 'snowboard.jpg' in html, "Image URL should be in HTML"
    assert 'Size: 156cm' in html, "Variant should be in HTML"

    print("✓ All assertions passed for cart HTML generation")

    # Test with empty cart
    empty_html = service._generate_cart_items_html([])
    assert 'Your cart is empty' in empty_html, "Empty cart message should be shown"
    print("✓ Empty cart handling works correctly")

    # Test with multiple items
    multi_items = [
        {
            'name': 'Snowboard',
            'price': 600.00,
            'quantity': 1,
            'image_url': 'https://example.com/board.jpg'
        },
        {
            'name': 'Bindings',
            'price': 150.00,
            'quantity': 2,
            'image_url': ''  # No image
        }
    ]

    multi_html = service._generate_cart_items_html(multi_items)
    assert 'Snowboard' in multi_html, "First item should be in HTML"
    assert 'Bindings' in multi_html, "Second item should be in HTML"
    assert '$300.00' in multi_html, "Total for 2x bindings should be $300"
    print("✓ Multiple items handling works correctly")

def test_template_content():
    """Test that the checkout abandonment template has HTML structure"""
    service = TemplateTriggerService()

    template = service._get_template_content('checkout_abandonment')

    print("Checking template content...")

    # Verify HTML structure
    assert '<!DOCTYPE html>' in template, "Template should have DOCTYPE"
    assert '<html>' in template, "Template should have html tag"
    assert '<body' in template, "Template should have body tag"
    assert 'Hi {{first_name}}' in template, "Template should have personalized greeting"
    assert '{{cart_items_html}}' in template, "Template should include cart items placeholder"
    assert '{{cart_value}}' in template, "Template should include cart value"
    assert '{{checkout_recovery_url}}' in template, "Template should include checkout URL"
    assert 'background-color: #007bff' in template, "Template should have styled CTA button"

    print("✓ Template has correct HTML structure")

    # Verify no confusing subject line in body
    assert 'Subject:' not in template, "Template should not have 'Subject:' in body"
    print("✓ No confusing subject line in body")

    # Verify no markdown
    assert '**' not in template, "Template should not have markdown bold"
    assert '###' not in template, "Template should not have markdown headers"

    print("✓ All template assertions passed")

if __name__ == "__main__":
    print("="*80)
    print("Testing Checkout Abandonment Email Improvements")
    print("="*80 + "\n")

    test_cart_items_html_generation()
    print()
    test_template_content()

    print("\n" + "="*80)
    print("All tests passed! ✓")
    print("="*80)
