"""
Migration: Fix content_templates to use proper HTML instead of markdown

This migration:
1. Removes "Subject:" lines from email body templates
2. Replaces markdown formatting with proper HTML
3. Adds styled CTA buttons instead of text links
4. Ensures professional email formatting

Usage:
    cd yona-marketing/backend
    python migrations/fix_content_templates_html.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def fix_content_templates_html():
    """Fix content templates to use proper HTML formatting."""

    # Define updated checkout abandonment templates with proper HTML
    checkout_templates = [
        {
            "brand_voice": "friendly",
            "subject_tpl": "{customer_name}, you left ${cart_value} in your cart! 💸",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2 style="color: #333; font-size: 24px; margin-bottom: 20px;">Hi {customer_name},</h2>

    <p style="font-size: 16px; margin-bottom: 20px;">You were so close to completing your purchase! We noticed you started checkout but didn't quite finish.</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        <h3 style="margin-top: 0; color: #007bff; font-size: 20px;">Your Cart</h3>
        {product_images_section}
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right; border-top: 2px solid #ddd; padding-top: 10px;">
            Total: {cart_value}
        </div>
    </div>

    <div style="margin: 20px 0;">
        {ai_generated_body}
    </div>

    <div style="text-align: center; margin: 30px 0;">
        <a href="{checkout_url}" style="display: inline-block; padding: 15px 40px; background-color: #007bff; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete My Purchase
        </a>
    </div>

    <p style="font-size: 14px; color: #666; margin-top: 30px;">
        If you had any trouble or have questions, just reply to this email. We're here to help!
    </p>

    <p style="font-size: 16px; margin-top: 20px;">
        Cheers,<br>
        The {store_name} Team
    </p>

    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
    <p style="font-size: 12px; color: #999; text-align: center;">
        <a href="{unsubscribe_url}" style="color: #999;">Unsubscribe</a> |
        {store_name} |
        <a href="{store_domain}" style="color: #999;">Visit Store</a>
    </p>
</body>
</html>"""
        },
        {
            "brand_voice": "professional",
            "subject_tpl": "Complete Your Purchase - We're Here to Help",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2 style="color: #333; font-size: 24px; margin-bottom: 20px;">Dear {customer_name},</h2>

    <p style="font-size: 16px; margin-bottom: 20px;">We noticed you began the checkout process but didn't complete your purchase.</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        <h3 style="margin-top: 0; color: #007bff; font-size: 20px;">Your Order Summary</h3>
        {product_images_section}
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right; border-top: 2px solid #ddd; padding-top: 10px;">
            Total: {cart_value}
        </div>
    </div>

    <div style="margin: 20px 0;">
        {ai_generated_body}
    </div>

    <p style="font-size: 16px; color: #555; margin: 20px 0;">
        These items are still available. If you experienced any issues during checkout or have questions, please don't hesitate to contact us.
    </p>

    <div style="text-align: center; margin: 30px 0;">
        <a href="{checkout_url}" style="display: inline-block; padding: 15px 40px; background-color: #007bff; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete Order
        </a>
    </div>

    <p style="font-size: 14px; color: #666; margin-top: 30px;">
        Best regards,<br>
        {store_name} Customer Service Team
    </p>

    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
    <p style="font-size: 12px; color: #999; text-align: center;">
        <a href="{unsubscribe_url}" style="color: #999;">Unsubscribe</a> |
        {store_name} |
        <a href="{store_domain}" style="color: #999;">Visit Store</a>
    </p>
</body>
</html>"""
        },
        {
            "brand_voice": "playful",
            "subject_tpl": "So close! Your {cart_count} items are waiting 🛒✨",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2 style="color: #333; font-size: 24px; margin-bottom: 20px;">Hey {customer_name}! 👋</h2>

    <p style="font-size: 16px; margin-bottom: 20px;">You were just one step away from making these awesome items yours! 🎉</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        <h3 style="margin-top: 0; color: #ff6b6b; font-size: 20px;">Your Cart 🛒</h3>
        {product_images_section}
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right; border-top: 2px solid #ddd; padding-top: 10px;">
            Total: {cart_value}
        </div>
    </div>

    <div style="margin: 20px 0;">
        {ai_generated_body}
    </div>

    <p style="font-size: 16px; color: #555; margin: 20px 0;">
        Don't let them slip away — they're practically begging to come home with you! 😄
    </p>

    <div style="text-align: center; margin: 30px 0;">
        <a href="{checkout_url}" style="display: inline-block; padding: 15px 40px; background-color: #ff6b6b; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete My Purchase 🚀
        </a>
    </div>

    <p style="font-size: 14px; color: #666; margin-top: 30px;">
        Stay awesome!<br>
        ✨ The {store_name} Team
    </p>

    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
    <p style="font-size: 12px; color: #999; text-align: center;">
        <a href="{unsubscribe_url}" style="color: #999;">Unsubscribe</a> |
        {store_name} |
        <a href="{store_domain}" style="color: #999;">Visit Store</a>
    </p>
</body>
</html>"""
        },
        {
            "brand_voice": "minimal",
            "subject_tpl": "Complete your purchase",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <p style="font-size: 16px; margin-bottom: 20px;">Your checkout was not completed.</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        {product_images_section}
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right; border-top: 2px solid #ddd; padding-top: 10px;">
            Total: {cart_value}
        </div>
    </div>

    <div style="margin: 20px 0;">
        {ai_generated_body}
    </div>

    <div style="text-align: center; margin: 30px 0;">
        <a href="{checkout_url}" style="display: inline-block; padding: 15px 40px; background-color: #333; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete Purchase
        </a>
    </div>

    <p style="font-size: 14px; color: #666; margin-top: 30px;">
        Need help? Reply to this email.
    </p>

    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
    <p style="font-size: 12px; color: #999; text-align: center;">
        <a href="{unsubscribe_url}" style="color: #999;">Unsubscribe</a>
    </p>
</body>
</html>"""
        }
    ]

    # Define cart abandonment templates with proper HTML
    cart_templates = [
        {
            "brand_voice": "friendly",
            "subject_tpl": "{customer_name}, you left something awesome in your cart! 🛒",
            "body_tpl": """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h2 style="color: #333; font-size: 24px; margin-bottom: 20px;">Hi {customer_name},</h2>

    <p style="font-size: 16px; margin-bottom: 20px;">We noticed you left some amazing items in your cart! Don't worry, we've saved them for you.</p>

    <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
        <h3 style="margin-top: 0; color: #007bff; font-size: 20px;">Your Saved Items</h3>
        {product_images_section}
        <div style="font-size: 18px; font-weight: bold; margin-top: 15px; text-align: right; border-top: 2px solid #ddd; padding-top: 10px;">
            Cart Total: {cart_value}
        </div>
    </div>

    <div style="margin: 20px 0;">
        {ai_generated_body}
    </div>

    <div style="text-align: center; margin: 30px 0;">
        <a href="{checkout_url}" style="display: inline-block; padding: 15px 40px; background-color: #007bff; color: #ffffff; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 16px;">
            Complete My Purchase
        </a>
    </div>

    <p style="font-size: 14px; color: #666; margin-top: 30px;">
        Cheers,<br>
        The {store_name} Team
    </p>

    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
    <p style="font-size: 12px; color: #999; text-align: center;">
        <a href="{unsubscribe_url}" style="color: #999;">Unsubscribe</a> |
        {store_name}
    </p>
</body>
</html>"""
        }
    ]

    with engine.connect() as conn:
        # Update checkout abandonment templates
        print("Updating checkout_abandonment templates...")
        for template in checkout_templates:
            try:
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'checkout_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})

                existing = result.fetchone()

                if existing:
                    conn.execute(text("""
                        UPDATE content_templates
                        SET body_tpl = :body_tpl,
                            subject_tpl = :subject_tpl
                        WHERE campaign_type = 'checkout_abandonment'
                        AND brand_voice = :brand_voice
                    """), {
                        "body_tpl": template["body_tpl"],
                        "subject_tpl": template["subject_tpl"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"  ✓ Updated checkout_abandonment/{template['brand_voice']}")
                else:
                    conn.execute(text("""
                        INSERT INTO content_templates (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('checkout_abandonment', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"  ✓ Created checkout_abandonment/{template['brand_voice']}")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with checkout_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()

        # Update cart abandonment templates
        print("\nUpdating cart_abandonment templates...")
        for template in cart_templates:
            try:
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'cart_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})

                existing = result.fetchone()

                if existing:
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
                    print(f"  ✓ Updated cart_abandonment/{template['brand_voice']}")
                else:
                    conn.execute(text("""
                        INSERT INTO content_templates (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('cart_abandonment', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"  ✓ Created cart_abandonment/{template['brand_voice']}")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with cart_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()

    print("\n✓ Content templates migration completed!")


if __name__ == "__main__":
    fix_content_templates_html()
