"""
Migration: Update cart abandonment templates to use {product_images_section} placeholder

This migration adds {product_images_section} placeholder to cart abandonment templates,
similar to post-purchase templates. This ensures product images are positioned
correctly in the email.

Usage:
    cd yona-marketing/backend
    python migrations/update_cart_templates_with_image_placeholder.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def update_cart_abandonment_templates():
    """Update cart abandonment templates to include {product_images_section} placeholder."""
    
    # Define updated templates with {product_images_section} placeholder
    updated_templates = [
        {
            "brand_voice": "friendly",
            "subject_tpl": "You left something behind, {customer_name}! 👋",
            "body_tpl": """Hi {customer_name},

{ai_generated_body}

{product_images_section}

Come back whenever you're ready. We're here to help if you have any questions!

Cheers,
The Team"""
        },
        {
            "brand_voice": "professional",
            "subject_tpl": "Complete Your Order - Items Reserved",
            "body_tpl": """Dear Valued Customer,

{ai_generated_body}

These items are reserved for you.

{product_images_section}

Complete your purchase to secure your selection.

[Complete Order]

Best regards,
Customer Service Team"""
        },
        {
            "brand_voice": "playful",
            "subject_tpl": "Your cart is having FOMO 😱",
            "body_tpl": """Hey there!

{ai_generated_body}

{product_images_section}

Don't leave them hanging — they've been practicing their best poses just for you! 🧘‍♀️

[Rescue Your Cart]

Stay awesome!
✨ The Fun Fitness Crew"""
        },
        {
            "brand_voice": "minimal",
            "subject_tpl": "Your cart is waiting",
            "body_tpl": """Your shopping cart has been saved.

{ai_generated_body}

{product_images_section}

[Complete Purchase]

Questions? Reply to this email."""
        }
    ]
    
    with engine.connect() as conn:
        for template in updated_templates:
            try:
                # Check if template exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'cart_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})
                
                existing = result.fetchone()
                
                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE content_templates
                        SET body_tpl = :body_tpl,
                            subject_tpl = :subject_tpl
                        WHERE campaign_type = 'cart_abandonment'
                        AND brand_voice = :brand_voice
                    """), {
                        "body_tpl": template["body_tpl"],
                        "subject_tpl": template["subject_tpl"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"✓ Updated cart_abandonment/{template['brand_voice']} template")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('cart_abandonment', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"✓ Created cart_abandonment/{template['brand_voice']} template")
                
                conn.commit()
                
            except Exception as e:
                print(f"✗ Error updating cart_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()
    
    print("\nMigration completed!")


if __name__ == "__main__":
    update_cart_abandonment_templates()
