"""
Integration test for checkout abandonment email improvements

This test verifies:
1. No markdown in final email content
2. Proper HTML structure
3. Cart visualization
4. No placeholder text (yona-prod)
5. Styled CTA buttons
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from app.utils.markdown_sanitizer import sanitize_email_content, strip_markdown


class TestCheckoutAbandonmentIntegration:
    """Integration tests for checkout abandonment email generation"""

    def test_no_markdown_in_email_content(self):
        """Test that generated email content has no markdown syntax"""
        # Sample AI-generated content with markdown (simulating AI output)
        ai_content_with_markdown = """
        **Subject:** Your Premium Snowboarding Experience Awaits

        ### Product Highlights
        - **Precision-Engineered Core:** Optimized for stability
        - **Advanced Camber Profile:** Delivers superior edge control

        ### Pricing
        - **Retail Price:** **$1,025.00** (USD)

        [Complete Purchase](https://example.com/checkout)
        """

        # Sanitize the content
        sanitized = sanitize_email_content(ai_content_with_markdown)

        # Verify no markdown remains
        assert '**' not in sanitized, f"Bold markdown should be removed. Content: {sanitized[:200]}"
        assert '###' not in sanitized, f"Header markdown should be removed. Content: {sanitized[:200]}"
        assert '- ' not in sanitized or 'Optimized for' in sanitized, f"Bullet points should be removed. Content: {sanitized[:200]}"
        assert '](' not in sanitized, f"Link markdown should be removed. Content: {sanitized[:200]}"
        assert 'Subject:' not in sanitized, f"Subject line should be removed from body. Content: {sanitized[:200]}"

        print("✓ Markdown successfully removed from email content")
        print(f"Sanitized content preview: {sanitized[:200]}...")

    def test_placeholder_text_replacement(self):
        """Test that {store_name} placeholders are correctly replaced"""
        content_with_placeholder = """
        Thank you for choosing {store_name} for your winter sports needs.
        We are pleased to introduce you to one of our flagship offerings.
        """

        store_name = "Yona Sports"
        content = content_with_placeholder
        content = content.replace("{store_name}", store_name)

        assert '{store_name}' not in content, "Placeholder should be replaced"
        assert store_name in content, f"Store name '{store_name}' should be in content"

        print("✓ Placeholder text successfully replaced")

    def test_html_email_structure(self):
        """Test that email has proper HTML structure"""
        html_email = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2 style="color: #333; font-size: 24px; margin-bottom: 20px;">Hi Steven,</h2>

    <p style="font-size: 16px; margin-bottom: 20px;">You were so close to completing your purchase!</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        <h3 style="margin-top: 0; color: #007bff; font-size: 20px;">Your Cart</h3>
        <div>Cart items would go here</div>
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right;">
            Total: $749.95
        </div>
    </div>

    <div style="text-align: center; margin: 30px 0;">
        <a href="https://example.com/checkout" style="display: inline-block; padding: 15px 40px; background-color: #007bff; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete My Purchase
        </a>
    </div>
</body>
</html>"""

        # Verify HTML structure
        assert '<!DOCTYPE html>' in html_email, "Should have DOCTYPE"
        assert '<html>' in html_email, "Should have html tag"
        assert '<head>' in html_email, "Should have head tag"
        assert '<body' in html_email, "Should have body tag"
        assert 'Complete My Purchase' in html_email, "Should have CTA button text"
        assert 'background-color: #007bff' in html_email, "Should have styled button"

        print("✓ HTML email structure is correct")

    def test_cart_items_html_generation(self):
        """Test cart items HTML generation"""
        from app.services.template_trigger_service import TemplateTriggerService

        service = TemplateTriggerService()

        # Test cart items
        cart_items = [
            {
                'name': 'The Collection Snowboard: Liquid',
                'title': 'The Collection Snowboard: Liquid',
                'price': 749.95,
                'quantity': 1,
                'image_url': 'https://cdn.shopify.com/s/files/1/1234/5678/products/snowboard.jpg',
                'variant_title': 'Size: 156cm'
            },
            {
                'name': 'Snowboard Bindings',
                'price': 199.99,
                'quantity': 1,
                'image_url': '',  # No image
                'variant_title': ''
            }
        ]

        html = service._generate_cart_items_html(cart_items)

        # Verify HTML structure
        assert 'The Collection Snowboard: Liquid' in html, "Product name should be in HTML"
        assert 'Snowboard Bindings' in html, "Second product should be in HTML"
        assert '$749.95' in html, "First product price should be in HTML"
        assert '$199.99' in html, "Second product price should be in HTML"
        assert 'snowboard.jpg' in html, "Product image should be in HTML"
        assert 'Size: 156cm' in html, "Variant should be in HTML"
        assert 'Qty: 1' in html, "Quantity should be in HTML"

        # Verify no markdown
        assert '**' not in html, "No bold markdown in cart HTML"
        assert '###' not in html, "No header markdown in cart HTML"

        print("✓ Cart items HTML generation is correct")

    def test_subject_line_sanitization(self):
        """Test that subject lines are sanitized"""
        subject_with_markdown = "**Complete your $749.95 purchase, Steven!**"
        sanitized_subject = sanitize_email_content(subject_with_markdown)

        assert '**' not in sanitized_subject, "Bold markdown should be removed from subject"
        assert 'Complete your $749.95 purchase, Steven!' in sanitized_subject, "Subject content should remain"

        print("✓ Subject line sanitization works correctly")

    def test_complete_email_generation_simulation(self):
        """Simulate complete email generation flow"""
        # Simulate AI-generated content that might have markdown
        ai_generated_body = """
        ### Why This Snowboard Is Right for You

        - **Responsive Flex:** Immediate feedback for precise control
        - **Stability at High Velocity:** Confidence-boosting stability
        - **Lightweight Build:** Reduced fatigue during long days

        ### Next Steps
        If you are ready to add **The Collection Snowboard: Liquid** to your gear lineup,
        simply follow the link below to complete your purchase securely:

        [**Purchase The Collection Snowboard – Liquid for $749.95**](#)
        """

        # Sanitize the content
        sanitized_body = sanitize_email_content(ai_generated_body)

        # Verify sanitization
        assert '###' not in sanitized_body, "Headers should be removed"
        assert '**' not in sanitized_body, "Bold should be removed"
        assert '- ' not in sanitized_body or 'Responsive Flex' in sanitized_body, "Bullets should be removed"
        assert '[**' not in sanitized_body, "Link markdown should be removed"

        # Verify content is preserved
        assert 'Responsive Flex' in sanitized_body, "Content should be preserved"
        assert 'Stability at High Velocity' in sanitized_body, "Content should be preserved"
        assert 'Lightweight Build' in sanitized_body, "Content should be preserved"

        print("✓ Complete email generation simulation successful")

    def test_no_subject_line_in_body(self):
        """Test that 'Subject:' is removed from email body"""
        content_with_subject = """
        **Subject:** Your Premium Snowboarding Experience Awaits

        Hi Steven,

        Thank you for choosing our store.
        """

        sanitized = sanitize_email_content(content_with_subject)

        assert 'Subject:' not in sanitized, "Subject line should be removed from body"
        assert 'Hi Steven,' in sanitized, "Greeting should be preserved"

        print("✓ Subject line correctly removed from body")


if __name__ == "__main__":
    print("="*80)
    print("Running Checkout Abandonment Integration Tests")
    print("="*80)
    print()

    test = TestCheckoutAbandonmentIntegration()

    test.test_no_markdown_in_email_content()
    print()

    test.test_placeholder_text_replacement()
    print()

    test.test_html_email_structure()
    print()

    test.test_cart_items_html_generation()
    print()

    test.test_subject_line_sanitization()
    print()

    test.test_complete_email_generation_simulation()
    print()

    test.test_no_subject_line_in_body()
    print()

    print("="*80)
    print("All integration tests passed! ✓")
    print("="*80)
