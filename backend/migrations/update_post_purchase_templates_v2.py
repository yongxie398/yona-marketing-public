#!/usr/bin/env python3
"""Update post_purchase content templates with order details and review CTA"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_post_purchase_templates():
    """Update post_purchase content templates with best practices"""
    
    templates = [
        {
            "campaign_type": "post_purchase",
            "brand_voice": "friendly",
            "subject_tpl": "Thanks for your purchase, {customer_name}! 🎉",
            "body_tpl": """Hi {customer_name},

Thank you for your order! We're excited to get your items to you.

{ai_generated_body}

{review_section}Order Summary:
{order_items}

{product_images_section}Order Details:
• Order #: {order_number}
• Date: {order_date}
• Total: {order_total}

Thanks for being part of our community!

Best,
The {store_name} Team"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "professional",
            "subject_tpl": "Thank you for your recent purchase",
            "body_tpl": """Dear {customer_name},

Thank you for choosing {store_name}. We appreciate your business and are processing your order now.

{ai_generated_body}

{review_section}Order Summary:
{order_items}

{product_images_section}Order Details:
• Order #: {order_number}
• Date: {order_date}
• Total: {order_total}

We look forward to serving you again.

Sincerely,
{store_name} Customer Service"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "playful",
            "subject_tpl": "You rock, {customer_name}! 🎊",
            "body_tpl": """Hey {customer_name}! 👋

Woohoo! Your order is confirmed and we're getting it ready! 🚀

{ai_generated_body}

{review_section}What You Ordered:
{order_items}

{product_images_section}Your Order Details:
• Order #: {order_number}
• Date: {order_date}
• Total: {order_total}

Stay awesome!

✌️ The {store_name} Crew"""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "minimal",
            "subject_tpl": "Thanks for your order",
            "body_tpl": """Hi {customer_name},

Thanks for your order!

{ai_generated_body}

{review_section}Items:
{order_items}

{product_images_section}Order: {order_number} | {order_date} | {order_total}

Thanks,
{store_name}"""
        }
    ]
    
    try:
        with engine.connect() as conn:
            for template in templates:
                # Check if template already exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = :campaign_type
                    AND brand_voice = :brand_voice
                """), {
                    "campaign_type": template["campaign_type"],
                    "brand_voice": template["brand_voice"]
                })
                
                existing = result.fetchone()
                
                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE content_templates
                        SET subject_tpl = :subject_tpl,
                            body_tpl = :body_tpl
                        WHERE id = :id
                    """), {
                        "id": existing[0],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"✓ Updated content template: {template['campaign_type']} - {template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates
                        (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), template)
                    print(f"✓ Added content template: {template['campaign_type']} - {template['brand_voice']}")
                
                conn.commit()
        
        print("\n✅ Post-purchase content templates updated successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    update_post_purchase_templates()
