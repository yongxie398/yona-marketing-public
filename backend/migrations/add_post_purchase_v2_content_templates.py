#!/usr/bin/env python3
"""Add post_purchase V2 content templates with modular HTML structure"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_post_purchase_v2_content_templates():
    """Add post_purchase V2 content template with unified visual design"""

    # Main email body template with modular structure
    body_template = '''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Order Confirmation</title>
</head>
<body style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f4f4f4; margin: 0; padding: 20px;">
    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff;">
        
        <!-- Header -->
        <div style="text-align: center; padding: 30px 0 20px 0;">
            <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
            <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Thank you for your order!</h1>
        </div>
        
        <!-- AI Bridge -->
        <div style="padding: 0 20px;">
            <p style="font-size: 16px; font-weight: 600;">Hi {customer_name},</p>
            <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
        </div>
        
        <!-- Order Card (Grey with Dashed Border) -->
        <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
            
            <!-- Order Header -->
            <table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 20px; border-bottom: 1px solid #dee2e6; padding-bottom: 15px;">
                <tr>
                    <td style="font-size: 18px; font-weight: bold;">Order #{order_number}</td>
                    <td align="right"><span style="background: #e9ecef; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold; letter-spacing: 1px;">CONFIRMED</span></td>
                </tr>
                <tr>
                    <td style="font-size: 13px; color: #6c757d; padding-top: 5px;">{order_date}</td>
                    <td align="right" style="font-size: 15px; font-weight: bold; padding-top: 5px;">Total: {order_total}</td>
                </tr>
            </table>
            
            <!-- Items Purchased -->
            <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Items Purchased</p>
            {order_items_html}
            
            <!-- Recommendations (White Cards) -->
            <div style="margin-top: 25px; padding-top: 20px; border-top: 1px solid #dee2e6;">
                <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Complete the Collection</p>
                {recommendations_section_html}
            </div>
        </div>
        
        <!-- CTA Button (Pill-shaped) -->
        <div style="text-align: center; padding: 30px 0;">
            <a href="{accessories_collection_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
                Explore Accessories
            </a>
        </div>
        
        <!-- Footer -->
        <div style="text-align: center; padding: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
            <p>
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

    # Order items snippet template
    order_items_snippet = '''<table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 12px;">
  <tr>
    <td width="55">
      <img src="{img}" width="50" height="50" style="border-radius: 6px; border: 1px solid #eee; object-fit: cover;">
    </td>
    <td style="padding-left: 12px; font-size: 14px;">
      <strong>{title}</strong><br>
      <span style="color:#888;">Qty: {qty}</span>
    </td>
    <td align="right" style="font-size: 14px; font-weight: 600;">{price}</td>
  </tr>
</table>'''

    # Recommendations snippet template (2-column grid)
    recommendations_snippet = '''<table width="100%" border="0" cellspacing="0" cellpadding="8">
  <tr>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
      <img src="{rec_img_1}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
      <p style="font-size: 12px; margin: 0 0 4px 0; color: #1a1a1a;"><strong>{rec_title_1}</strong></p>
      <p style="font-size: 12px; color: #007bff; margin: 0; font-weight: bold;">{rec_price_1}</p>
    </td>
    <td width="50%" valign="top" style="background: #ffffff; border-radius: 8px; border: 1px solid #efefef; text-align: center; padding: 12px;">
      <img src="{rec_img_2}" width="100%" style="border-radius: 4px; max-width: 100px; margin-bottom: 8px;">
      <p style="font-size: 12px; margin: 0 0 4px 0; color: #1a1a1a;"><strong>{rec_title_2}</strong></p>
      <p style="font-size: 12px; color: #007bff; margin: 0; font-weight: bold;">{rec_price_2}</p>
    </td>
  </tr>
</table>'''

    templates = [
        {
            "campaign_type": "post_purchase",
            "subject_tpl": "Thank you for your order from {store_name}!",
            "body_tpl": body_template,
            "order_items_snippet": order_items_snippet,
            "recommendations_snippet": recommendations_snippet
        }
    ]

    try:
        with engine.connect() as conn:
            for template in templates:
                # Check if template already exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = :campaign_type
                """), {
                    "campaign_type": template["campaign_type"]
                })

                existing = result.fetchone()

                if existing:
                    # Update existing template (without updated_at column)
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
                    print(f"✓ Updated content template: {template['campaign_type']}")
                else:
                    # Insert new template (check for created_at column existence)
                    try:
                        conn.execute(text("""
                            INSERT INTO content_templates
                            (id, campaign_type, subject_tpl, body_tpl, created_at)
                            VALUES (gen_random_uuid(), :campaign_type, :subject_tpl, :body_tpl, NOW())
                        """), {
                            "campaign_type": template["campaign_type"],
                            "subject_tpl": template["subject_tpl"],
                            "body_tpl": template["body_tpl"]
                        })
                    except:
                        # Fallback without timestamp columns
                        conn.execute(text("""
                            INSERT INTO content_templates
                            (id, campaign_type, subject_tpl, body_tpl)
                            VALUES (gen_random_uuid(), :campaign_type, :subject_tpl, :body_tpl)
                        """), {
                            "campaign_type": template["campaign_type"],
                            "subject_tpl": template["subject_tpl"],
                            "body_tpl": template["body_tpl"]
                        })
                    print(f"✓ Added content template: {template['campaign_type']}")

                conn.commit()

        print("\n✅ Post-purchase V2 content templates added successfully!")
        print(f"   - Subject: Thank you for your order from {{store_name}}!")
        print(f"   - Features: Dashed border order card, pill-shaped CTA, white recommendation cards")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    add_post_purchase_v2_content_templates()
