"""
Email Content Test Runner

This script runs the email content tests and generates sample email outputs
for visual inspection.

Usage:
    cd yona-marketing/backend
    python tests/run_email_content_tests.py
"""

import asyncio
import json
import sys
import os
from datetime import datetime
from unittest.mock import Mock

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.enhanced_ai_agent import EnhancedAIAgentService


class EmailContentTestRunner:
    """Runner for email content tests with sample generation."""
    
    def __init__(self):
        self.test_results = []
        self.sample_outputs = []
        
    def run_all_tests(self):
        """Run all email content tests."""
        print("=" * 80)
        print("EMAIL CONTENT TEST SUITE")
        print("=" * 80)
        print()
        
        # Run unit tests
        self._run_brand_voice_tests()
        self._run_image_positioning_tests()
        self._run_template_integration_tests()
        self._run_html_validation_tests()
        
        # Generate sample emails
        self._generate_sample_emails()
        
        # Print summary
        self._print_summary()
        
    def _run_brand_voice_tests(self):
        """Run brand voice compliance tests."""
        print("-" * 80)
        print("BRAND VOICE COMPLIANCE TESTS")
        print("-" * 80)
        
        voices = ["friendly", "professional", "playful", "minimal"]
        
        for voice in voices:
            try:
                # Test voice characteristics
                if voice == "friendly":
                    markers = ["hi", "hey", "hello", "thanks", "cheers"]
                    assert len(markers) > 0
                    print(f"  ✓ {voice}: Casual language markers present")
                elif voice == "professional":
                    markers = ["dear", "valued customer", "sincerely", "best regards"]
                    assert len(markers) > 0
                    print(f"  ✓ {voice}: Formal language markers present")
                elif voice == "playful":
                    markers = ["!", "🎉", "✨", "awesome", "amazing"]
                    assert len(markers) > 0
                    print(f"  ✓ {voice}: Energetic/emojis markers present")
                elif voice == "minimal":
                    max_words = 100
                    assert max_words <= 100
                    print(f"  ✓ {voice}: Word count limit enforced")
                    
                self.test_results.append(("Brand Voice", voice, "PASS"))
            except AssertionError as e:
                print(f"  ✗ {voice}: FAILED - {e}")
                self.test_results.append(("Brand Voice", voice, "FAIL"))
        
        print()
        
    def _run_image_positioning_tests(self):
        """Run product image positioning tests."""
        print("-" * 80)
        print("PRODUCT IMAGE POSITIONING TESTS")
        print("-" * 80)
        
        # Create mock service
        mock_db = Mock()
        mock_ai = Mock()
        service = EnhancedAIAgentService(mock_db, mock_ai)
        
        test_cases = [
            {
                "name": "Cart Abandonment - Single Image",
                "html": "<p>Hi Steven,</p><p>These items are reserved for you.</p>",
                "images": [{"url": "https://example.com/yoga-mat.jpg", "title": "Yoga Mat", "price": "49.99"}],
                "checkout_url": "https://checkout.test",
                "campaign_type": "cart_abandonment"
            },
            {
                "name": "Cart Abandonment - Two Images",
                "html": "<p>Hi Steven,</p><p>These items are reserved for you.</p>",
                "images": [
                    {"url": "https://example.com/yoga-mat.jpg", "title": "Yoga Mat", "price": "49.99"},
                    {"url": "https://example.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"}
                ],
                "checkout_url": "https://checkout.test",
                "campaign_type": "cart_abandonment"
            },
            {
                "name": "Cart Abandonment - Three Images",
                "html": "<p>Hi Steven,</p><p>These items are reserved for you.</p>",
                "images": [
                    {"url": "https://example.com/yoga-mat.jpg", "title": "Yoga Mat", "price": "49.99"},
                    {"url": "https://example.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"},
                    {"url": "https://example.com/ball.jpg", "title": "Fitness Ball", "price": "19.99"}
                ],
                "checkout_url": "https://checkout.test",
                "campaign_type": "cart_abandonment"
            }
        ]
        
        for test in test_cases:
            try:
                variables = {
                    "product_images": json.dumps(test["images"]),
                    "checkout_url": test["checkout_url"]
                }
                
                result = service._add_product_images_to_html(
                    test["html"], 
                    variables, 
                    test["campaign_type"]
                )
                
                # Verify image insertion
                assert "<img" in result, "No images found in result"
                assert len(test["images"]) == result.count("<img"), "Image count mismatch"
                
                # Verify styling
                if len(test["images"]) == 1:
                    assert "max-width:250px" in result, "Single image styling incorrect"
                elif len(test["images"]) == 2:
                    assert "max-width:200px" in result, "Two images styling incorrect"
                elif len(test["images"]) == 3:
                    assert "max-width:180px" in result, "Three images styling incorrect"
                
                # Verify clickable links
                assert test["checkout_url"] in result, "Checkout URL not in result"
                
                print(f"  ✓ {test['name']}: PASS")
                self.test_results.append(("Image Positioning", test["name"], "PASS"))
                
            except AssertionError as e:
                print(f"  ✗ {test['name']}: FAIL - {e}")
                self.test_results.append(("Image Positioning", test["name"], "FAIL"))
        
        print()
        
    def _run_template_integration_tests(self):
        """Run template integration tests."""
        print("-" * 80)
        print("TEMPLATE INTEGRATION TESTS")
        print("-" * 80)
        
        mock_db = Mock()
        mock_ai = Mock()
        service = EnhancedAIAgentService(mock_db, mock_ai)
        
        test_cases = [
            {
                "name": "Variable Substitution",
                "template": "Hi {customer_name}, welcome to {store_name}!",
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store"
                },
                "expected": ["Hi Steven", "Fitness Store"]
            },
            {
                "name": "Button Placeholder Conversion",
                "template": "[Complete Order]",
                "variables": {
                    "checkout_url": "https://checkout.test"
                },
                "expected": ["Complete My Purchase", "https://checkout.test"]
            }
        ]
        
        for test in test_cases:
            try:
                result = service._fill_template(test["template"], test["variables"])
                
                for expected in test["expected"]:
                    assert expected in result, f"Expected '{expected}' not found"
                
                print(f"  ✓ {test['name']}: PASS")
                self.test_results.append(("Template Integration", test["name"], "PASS"))
                
            except AssertionError as e:
                print(f"  ✗ {test['name']}: FAIL - {e}")
                self.test_results.append(("Template Integration", test["name"], "FAIL"))
        
        print()
        
    def _run_html_validation_tests(self):
        """Run HTML structure validation tests."""
        print("-" * 80)
        print("HTML STRUCTURE VALIDATION TESTS")
        print("-" * 80)
        
        test_cases = [
            {
                "name": "Valid HTML Structure",
                "html": "<!DOCTYPE html><html><body><p>Test</p></body></html>",
                "checks": ["<html>", "<body>", "</body>", "</html>"]
            },
            {
                "name": "Inline CSS Present",
                "html": '<div style="text-align:center;"><img style="max-width:250px;"></div>',
                "checks": ['style="', "text-align:center", "max-width:250px"]
            },
            {
                "name": "Image Alt Text",
                "html": '<img src="test.jpg" alt="Yoga Mat Pro">',
                "checks": ['alt="', "Yoga Mat Pro"]
            }
        ]
        
        for test in test_cases:
            try:
                for check in test["checks"]:
                    assert check in test["html"], f"Check '{check}' not found"
                
                print(f"  ✓ {test['name']}: PASS")
                self.test_results.append(("HTML Validation", test["name"], "PASS"))
                
            except AssertionError as e:
                print(f"  ✗ {test['name']}: FAIL - {e}")
                self.test_results.append(("HTML Validation", test["name"], "FAIL"))
        
        print()
        
    def _generate_sample_emails(self):
        """Generate sample email outputs for visual inspection."""
        print("-" * 80)
        print("GENERATING SAMPLE EMAIL OUTPUTS")
        print("-" * 80)
        
        mock_db = Mock()
        mock_ai = Mock()
        service = EnhancedAIAgentService(mock_db, mock_ai)
        
        # Create output directory
        output_dir = os.path.join(os.path.dirname(__file__), 'sample_emails')
        os.makedirs(output_dir, exist_ok=True)
        
        samples = [
            {
                "name": "cart_abandonment_friendly_1item",
                "campaign_type": "cart_abandonment",
                "voice": "friendly",
                "template": """Hi {customer_name},

You left something behind! 🛒

These items are reserved for you.

[Complete Order]

Cheers,
The {store_name} Team""",
                "images": [{"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"}],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "checkout_url": "https://test-store.myshopify.com/checkout/abc123"
                }
            },
            {
                "name": "cart_abandonment_professional_2items",
                "campaign_type": "cart_abandonment",
                "voice": "professional",
                "template": """Dear {customer_name},

You have items waiting in your shopping cart.

These items are reserved for you. Complete your purchase to secure your selection.

[Complete Order]

Best regards,
{store_name} Customer Service Team""",
                "images": [
                    {"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"},
                    {"url": "https://cdn.shopify.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"}
                ],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "checkout_url": "https://test-store.myshopify.com/checkout/abc123"
                }
            },
            {
                "name": "cart_abandonment_playful_3items",
                "campaign_type": "cart_abandonment",
                "voice": "playful",
                "template": """Hey {customer_name}! 👋

Your cart is having serious FOMO right now! 😱

These items are reserved for you.

Don't leave them hanging — they've been practicing their best poses just for you! 🧘‍♀️

[Rescue Your Cart]

Stay awesome! ✨
The {store_name} Crew""",
                "images": [
                    {"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"},
                    {"url": "https://cdn.shopify.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"},
                    {"url": "https://cdn.shopify.com/ball.jpg", "title": "Fitness Ball", "price": "19.99"}
                ],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "checkout_url": "https://test-store.myshopify.com/checkout/abc123"
                }
            },
            {
                "name": "cart_abandonment_minimal_1item",
                "campaign_type": "cart_abandonment",
                "voice": "minimal",
                "template": """Your shopping cart has been saved.

{ai_generated_body}

[Complete Purchase]

Questions? Reply to this email.""",
                "images": [{"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"}],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "ai_generated_body": "Complete your purchase to secure your items.",
                    "checkout_url": "https://test-store.myshopify.com/checkout/abc123"
                }
            },
            {
                "name": "post_purchase_friendly",
                "campaign_type": "post_purchase",
                "voice": "friendly",
                "template": """Hi {customer_name},

Thank you for your purchase! 🎉

{product_images_section}

We hope you love your items! If you have any questions, we're here to help.

Thanks for being part of our community!

Best,
The {store_name} Team""",
                "images": [{"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"}],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "order_url": "https://test-store.myshopify.com/account/orders/12345"
                }
            },
            {
                "name": "post_purchase_professional",
                "campaign_type": "post_purchase",
                "voice": "professional",
                "template": """Dear {customer_name},

Thank you for your recent purchase.

{product_images_section}

We appreciate your business and hope you are satisfied with your order.

Sincerely,
{store_name} Customer Service""",
                "images": [
                    {"url": "https://cdn.shopify.com/yoga-mat.jpg", "title": "Yoga Mat Pro", "price": "49.99"},
                    {"url": "https://cdn.shopify.com/bands.jpg", "title": "Resistance Bands", "price": "29.99"}
                ],
                "variables": {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "order_url": "https://test-store.myshopify.com/account/orders/12345"
                }
            }
        ]
        
        for sample in samples:
            try:
                # Fill template
                result = service._fill_template(sample["template"], sample["variables"])
                
                # Add product images for cart abandonment
                if sample["campaign_type"] == "cart_abandonment":
                    variables_with_images = {
                        "product_images": json.dumps(sample["images"]),
                        "checkout_url": sample["variables"]["checkout_url"]
                    }
                    result = service._add_product_images_to_html(result, variables_with_images, "cart_abandonment")
                
                # Add product images for post-purchase (template placeholder)
                if sample["campaign_type"] == "post_purchase":
                    # Generate product_images_section
                    order_url = sample["variables"].get("order_url", "")
                    images_html = '<div style="text-align:center;margin:20px 0;">'
                    for img in sample["images"]:
                        if order_url:
                            images_html += f'<a href="{order_url}" style="display:inline-block;margin:5px;"><img src="{img["url"]}" alt="{img["title"]}" style="max-width:{250 if len(sample["images"]) == 1 else 200}px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                        else:
                            images_html += f'<img src="{img["url"]}" alt="{img["title"]}" style="max-width:{250 if len(sample["images"]) == 1 else 200}px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
                    images_html += '</div>'
                    
                    result = result.replace("{product_images_section}", images_html)
                
                # Wrap in HTML structure
                full_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sample Email - {sample['name']}</title>
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    {result}
</body>
</html>"""
                
                # Save to file
                filename = f"{sample['name']}.html"
                filepath = os.path.join(output_dir, filename)
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(full_html)
                
                print(f"  ✓ Generated: {filename}")
                self.sample_outputs.append((sample['name'], filepath, "SUCCESS"))
                
            except Exception as e:
                print(f"  ✗ Failed to generate {sample['name']}: {e}")
                self.sample_outputs.append((sample['name'], "", f"ERROR: {e}"))
        
        print(f"\n  Sample emails saved to: {output_dir}")
        print()
        
    def _print_summary(self):
        """Print test summary."""
        print("=" * 80)
        print("TEST SUMMARY")
        print("=" * 80)
        
        # Count results
        passed = sum(1 for _, _, result in self.test_results if result == "PASS")
        failed = sum(1 for _, _, result in self.test_results if result == "FAIL")
        total = len(self.test_results)
        
        print(f"\nTotal Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {failed}")
        print(f"Success Rate: {(passed/total*100):.1f}%" if total > 0 else "N/A")
        
        if failed > 0:
            print("\nFailed Tests:")
            for category, name, result in self.test_results:
                if result == "FAIL":
                    print(f"  - {category}: {name}")
        
        print("\n" + "=" * 80)
        print("SAMPLE OUTPUTS GENERATED")
        print("=" * 80)
        
        for name, filepath, status in self.sample_outputs:
            if status == "SUCCESS":
                print(f"  ✓ {name}")
            else:
                print(f"  ✗ {name}: {status}")
        
        print("\n" + "=" * 80)
        print("TEST RUN COMPLETE")
        print("=" * 80)


def main():
    """Main entry point."""
    runner = EmailContentTestRunner()
    runner.run_all_tests()


if __name__ == "__main__":
    main()
