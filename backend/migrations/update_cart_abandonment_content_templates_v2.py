#!/usr/bin/env python3
"""
Migration: Update cart abandonment content templates to V2 with "Gilded Pen" style

This migration updates the content_templates for cart_abandonment campaign
to match the unified visual design established for post-purchase campaigns.

Key improvements:
- Personalized greeting ("Hi {first_name}" instead of "Dear Valued Customer")
- Light-grey dashed-border card for cart items (matches post-purchase style)
- Pill-shaped black CTA button
- Table-based product layout for email client compatibility

Usage:
    cd yona-marketing/backend
    python migrations/update_cart_abandonment_content_templates_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_cart_abandonment_content_templates_v2():
    """Update cart abandonment content templates with improved V2 version."""

    # Main email body template with "Gilded Pen" unified style
    body_template = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cart Reminder</title>
</head>
<body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f4f4f4; margin: 0; padding: 20px;">
    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff;">
        
        <!-- Header -->
        <div style="text-align: center; padding: 30px 0 20px 0;">
            <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
        </div>
        
        <!-- Body -->
        <div style="padding: 0 20px;">
            <h1 style="font-size: 24px; margin: 0 0 15px 0; font-weight: 500;">Did you forget something?</h1>
            <p style="font-size: 16px; margin: 0 0 10px 0;">Hi {first_name},</p>
            <p style="font-size: 15px; color: #333; margin: 0 0 20px 0;">{ai_generated_body}</p>
        </div>
        
        <!-- Cart Items Card (Grey with Dashed Border) -->
        <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
            
            <!-- Cart Header -->
            <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin: 0 0 20px 0; letter-spacing: 1px;">Your Cart Summary</p>
            
            <!-- Product Items Section -->
            {product_images_section}
            
            <!-- Cart Total -->
            <div style="margin-top: 20px; border-top: 1px solid #dee2e6; padding-top: 15px; text-align: right;">
                <p style="font-size: 16px; margin: 0;">Total: <strong style="font-size: 18px;">{cart_value}</strong></p>
            </div>
        </div>
        
        <!-- CTA Button (Pill-shaped) -->
        <div style="text-align: center; padding: 30px 0;">
            <a href="{checkout_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
                Resume Checkout
            </a>
        </div>
        
        <!-- Footer -->
        <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
            <p style="margin: 0;">
                <a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a>
                •
                <a href="{help_url}" style="color: #bbb; text-decoration: none;">Help</a>
                •
                <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a>
            </p>
        </div>
        
    </div>
</body>
</html>'''

    templates = [
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "professional",
            "subject_tpl": "Your cart awaits, {first_name}",
            "body_tpl": body_template
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "friendly",
            "subject_tpl": "You left something behind, {first_name}!",
            "body_tpl": body_template
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "minimal",
            "subject_tpl": "Your cart is waiting",
            "body_tpl": body_template
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "playful",
            "subject_tpl": "{first_name}, your cart misses you!",
            "body_tpl": body_template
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
                    print(f"✓ Updated {template['campaign_type']} - {template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates
                        (id, campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :subject_tpl, :body_tpl)
                    """), template)
                    print(f"✓ Added {template['campaign_type']} - {template['brand_voice']}")

                conn.commit()

        print("\n✅ Cart abandonment V2 content templates updated successfully!")
        print("   - Personalized greeting: 'Hi {first_name}' instead of generic")
        print("   - Visual card design: Light-grey dashed-border (matches post-purchase)")
        print("   - Pill-shaped CTA: Black rounded button")
        print("   - Table-based product layout: Outlook-compatible alignment")
        print("   - Subject lines personalized with {first_name}")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    update_cart_abandonment_content_templates_v2()
