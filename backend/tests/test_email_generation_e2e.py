"""
End-to-End Email Generation Test

This test generates actual email content using:
1. Real database templates
2. Real AI service (if configured)
3. Real image positioning logic

It saves the generated emails for manual inspection.

Usage:
    cd yona-marketing/backend
    python tests/test_email_generation_e2e.py
"""

import asyncio
import json
import sys
import os
from datetime import datetime
from uuid import uuid4

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.core.config import settings
from app.db import engine
from sqlalchemy import text


class EmailGenerationE2ETest:
    """End-to-end email generation test."""
    
    def __init__(self):
        self.output_dir = os.path.join(os.path.dirname(__file__), 'generated_emails')
        os.makedirs(self.output_dir, exist_ok=True)
        
    async def run(self):
        """Run end-to-end email generation test."""
        print("=" * 80)
        print("END-TO-END EMAIL GENERATION TEST")
        print("=" * 80)
        print()
        
        # Test with different scenarios
        await self._test_cart_abandonment_variations()
        await self._test_post_purchase_variations()
        
        print()
        print(f"Generated emails saved to: {self.output_dir}")
        print()
        
    async def _test_cart_abandonment_variations(self):
        """Test cart abandonment email with different configurations."""
        print("-" * 80)
        print("CART ABANDONMENT EMAIL GENERATION")
        print("-" * 80)
        
        from app.services.enhanced_ai_agent import EnhancedAIAgentService
        from app.services.database_service import DatabaseService
        
        db_service = DatabaseService()
        
        try:
            from app.services.ai_service import ai_service
            ai_client = ai_service
        except:
            ai_client = None
            print("  ⚠ AI service not available, using template-only generation")
        
        service = EnhancedAIAgentService(db_service, ai_client)
        
        # Test cases with different product counts
        test_cases = [
            {
                "name": "cart_abandonment_1item_friendly",
                "voice": "friendly",
                "products": [
                    {"title": "Premium Yoga Mat", "price": "59.99", "image": "https://cdn.shopify.com/yoga-mat.jpg"}
                ],
                "checkout_url": "https://test-store.myshopify.com/checkout/abc123"
            },
            {
                "name": "cart_abandonment_2items_professional",
                "voice": "professional",
                "products": [
                    {"title": "Premium Yoga Mat", "price": "59.99", "image": "https://cdn.shopify.com/yoga-mat.jpg"},
                    {"title": "Resistance Bands Set", "price": "29.99", "image": "https://cdn.shopify.com/bands.jpg"}
                ],
                "checkout_url": "https://test-store.myshopify.com/checkout/def456"
            },
            {
                "name": "cart_abandonment_3items_playful",
                "voice": "playful",
                "products": [
                    {"title": "Premium Yoga Mat", "price": "59.99", "image": "https://cdn.shopify.com/yoga-mat.jpg"},
                    {"title": "Resistance Bands Set", "price": "29.99", "image": "https://cdn.shopify.com/bands.jpg"},
                    {"title": "Fitness Ball", "price": "24.99", "image": "https://cdn.shopify.com/ball.jpg"}
                ],
                "checkout_url": "https://test-store.myshopify.com/checkout/ghi789"
            }
        ]
        
        for test in test_cases:
            try:
                print(f"  Generating: {test['name']}...")
                
                # Build context
                context = {
                    "customer": {"first_name": "Steven", "email": "steven@example.com"},
                    "store": {"name": "Fitness Store", "brand_tone": test['voice']},
                    "cart": {"line_items": test['products']},
                    "product": test['products'][0] if test['products'] else {}
                }
                
                # Get template
                template = await service._get_content_template("cart_abandonment", test['voice'])
                
                if not template:
                    print(f"    ✗ No template found for {test['voice']}")
                    continue
                
                # Build variables
                variables = {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "brand_tone": test['voice'],
                    "checkout_url": test['checkout_url'],
                    "product_images": json.dumps([{
                        "url": p['image'],
                        "title": p['title'],
                        "price": p['price']
                    } for p in test['products']]),
                    "cart_items": "\n".join([f"• {p['title']} (${p['price']})" for p in test['products']]),
                    "cart_count": str(len(test['products'])),
                    "ai_generated_body": f"You have {len(test['products'])} item(s) waiting in your cart."
                }
                
                # Generate subject
                subject = template['subject_tpl'].replace("{customer_name}", "Steven").replace("{cart_count}", str(len(test['products'])))
                
                # Generate product_images_section for cart abandonment
                product_images_section = service._generate_product_images_section(variables, "cart_abandonment")
                variables['product_images_section'] = product_images_section
                
                # Generate body using template
                body = service._fill_template(template['body_tpl'], variables)
                
                # Wrap in HTML
                full_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{test['name']}</title>
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2>Subject: {subject}</h2>
    <hr>
    {body}
</body>
</html>"""
                
                # Save to file
                filepath = os.path.join(self.output_dir, f"{test['name']}.html")
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(full_html)
                
                print(f"    ✓ Generated: {test['name']}.html")
                
            except Exception as e:
                print(f"    ✗ Error generating {test['name']}: {e}")
                import traceback
                traceback.print_exc()
        
        print()
        
    async def _test_post_purchase_variations(self):
        """Test post-purchase email with different configurations."""
        print("-" * 80)
        print("POST-PURCHASE EMAIL GENERATION")
        print("-" * 80)
        
        from app.services.enhanced_ai_agent import EnhancedAIAgentService
        from app.services.database_service import DatabaseService
        
        db_service = DatabaseService()
        
        try:
            from app.services.ai_service import ai_service
            ai_client = ai_service
        except:
            ai_client = None
            print("  ⚠ AI service not available, using template-only generation")
        
        service = EnhancedAIAgentService(db_service, ai_client)
        
        test_cases = [
            {
                "name": "post_purchase_1item_friendly",
                "voice": "friendly",
                "products": [
                    {"title": "Premium Yoga Mat", "price": "59.99", "image": "https://cdn.shopify.com/yoga-mat.jpg"}
                ],
                "order_url": "https://test-store.myshopify.com/account/orders/12345"
            },
            {
                "name": "post_purchase_2items_professional",
                "voice": "professional",
                "products": [
                    {"title": "Premium Yoga Mat", "price": "59.99", "image": "https://cdn.shopify.com/yoga-mat.jpg"},
                    {"title": "Resistance Bands Set", "price": "29.99", "image": "https://cdn.shopify.com/bands.jpg"}
                ],
                "order_url": "https://test-store.myshopify.com/account/orders/67890"
            }
        ]
        
        for test in test_cases:
            try:
                print(f"  Generating: {test['name']}...")
                
                # Get template
                template = await service._get_content_template("post_purchase", test['voice'])
                
                if not template:
                    print(f"    ✗ No template found for {test['voice']}")
                    continue
                
                # Generate product images section
                order_url = test['order_url']
                images_html = '<div style="text-align:center;margin:20px 0;">'
                for p in test['products']:
                    width = 250 if len(test['products']) == 1 else 200
                    if order_url:
                        images_html += f'<a href="{order_url}" style="display:inline-block;margin:5px;"><img src="{p["image"]}" alt="{p["title"]}" style="max-width:{width}px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);"/></a>'
                    else:
                        images_html += f'<img src="{p["image"]}" alt="{p["title"]}" style="max-width:{width}px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,0.1);margin:5px;display:inline-block;"/>'
                images_html += '</div>'
                
                # Build variables
                variables = {
                    "customer_name": "Steven",
                    "store_name": "Fitness Store",
                    "product_images_section": images_html,
                    "ai_generated_body": "Thank you for your recent purchase! We hope you enjoy your items."
                }
                
                # Generate subject
                subject = template['subject_tpl'].replace("{customer_name}", "Steven")
                
                # Generate body using template
                body = service._fill_template(template['body_tpl'], variables)
                
                # Wrap in HTML
                full_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{test['name']}</title>
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2>Subject: {subject}</h2>
    <hr>
    {body}
</body>
</html>"""
                
                # Save to file
                filepath = os.path.join(self.output_dir, f"{test['name']}.html")
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(full_html)
                
                print(f"    ✓ Generated: {test['name']}.html")
                
            except Exception as e:
                print(f"    ✗ Error generating {test['name']}: {e}")
                import traceback
                traceback.print_exc()
        
        print()


async def main():
    """Main entry point."""
    test = EmailGenerationE2ETest()
    await test.run()


if __name__ == "__main__":
    asyncio.run(main())
