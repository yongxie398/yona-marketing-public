#!/usr/bin/env python3
"""
Migration: Update browse abandonment content templates to V2 with "Gilded Pen" style

This migration updates the content_templates for browse_abandonment campaign
to match the unified visual design established for cart abandonment and post-purchase campaigns.

Key improvements:
- Personalized greeting ("Hi {first_name}" instead of "Dear Valued Customer")
- Product Hero Card showing the specific viewed product (not cart items)
- Softer subject lines appropriate for browse context
- "View Product" CTA instead of "Complete Order" (lower friction)
- Unified "Gilded Pen" visual style with light-grey dashed-border card

Usage:
    cd yona-marketing/backend
    python migrations/update_browse_abandonment_content_templates_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_browse_abandonment_content_templates_v2():
    """Update browse abandonment content templates with improved V2 version."""

    # Main email body template with "Gilded Pen" unified style
    body_template = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Browse Reminder</title>
</head>
<body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f4f4f4; margin: 0; padding: 20px;">
    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff;">
        
        <!-- Branding Header -->
        <div style="text-align: center; padding: 30px 0 20px 0;">
            <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
        </div>
        
        <!-- Body -->
        <div style="padding: 0 20px;">
            <p style="font-size: 16px; font-weight: 600; margin: 0 0 10px 0;">Hi {first_name},</p>
            <p style="font-size: 15px; color: #333; margin: 0 0 20px 0;">{ai_generated_body}</p>
        </div>
        
        <!-- Product Hero Card (Grey with Dashed Border) -->
        <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px; text-align: center;">
            
            <!-- Recently Viewed Label -->
            <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin: 0 0 20px 0; letter-spacing: 1px;">Recently Viewed</p>
            
            <!-- Product Image -->
            <img src="{product_image_url}" width="200" style="border-radius: 8px; margin-bottom: 15px; border: 1px solid #eee; max-width: 100%; height: auto;" alt="{product_name}">
            
            <!-- Product Name -->
            <h3 style="margin: 0; font-size: 18px; color: #1a1a1a;">{product_name}</h3>
            
            <!-- Product Price -->
            <p style="font-size: 16px; font-weight: bold; color: #000; margin: 10px 0 0 0;">{product_price}</p>
        </div>
        
        <!-- CTA Button (Pill-shaped) -->
        <div style="text-align: center; padding: 20px 0 40px 0;">
            <a href="{product_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
                View Product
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
            "campaign_type": "browse_abandonment",
            "brand_voice": "professional",
            "subject_tpl": "Still thinking about it, {first_name}?",
            "body_tpl": body_template
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "friendly",
            "subject_tpl": "Take another look, {first_name}!",
            "body_tpl": body_template
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "minimal",
            "subject_tpl": "You recently viewed this",
            "body_tpl": body_template
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "playful",
            "subject_tpl": "{first_name}, your {product_name} misses you!",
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

        print("\n✅ Browse abandonment V2 content templates updated successfully!")
        print("   - Personalized greeting: 'Hi {first_name}' instead of generic")
        print("   - Product Hero Card: Shows the specific viewed product")
        print("   - Visual card design: Light-grey dashed-border (matches other campaigns)")
        print("   - Pill-shaped CTA: Black rounded 'View Product' button")
        print("   - Softer subject lines: Browse-appropriate hooks")
        print("   - All 4 brand voices: Professional, Friendly, Minimal, Playful")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    update_browse_abandonment_content_templates_v2()
