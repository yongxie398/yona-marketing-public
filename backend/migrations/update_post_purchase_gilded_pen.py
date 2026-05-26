"""
Migration: Update post-purchase templates with Gilded Pen aesthetic

This migration updates post-purchase templates with:
1. Order confirmation with CONFIRMED badge
2. Items purchased section with table-based layout
3. "Complete the Collection" recommendations section
4. Gilded Pen aesthetic styling

Usage:
    cd yona-marketing/backend
    python migrations/update_post_purchase_gilded_pen.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def get_body_template() -> str:
    """Generate the body template with Gilded Pen aesthetic."""
    return """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a; line-height: 1.6;">
  
  <!-- Header -->
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
    <h1 style="font-size: 24px; margin: 10px 0 0 0; font-weight: 500;">Thank you for your order!</h1>
  </div>

  <!-- Greeting & AI Content -->
  <div style="padding: 0 20px;">
    <p style="font-size: 16px; font-weight: 600;">Hi {customer_name},</p>
    <p style="font-size: 15px; color: #333;">{ai_generated_body}</p>
  </div>

  <!-- Order Details Card (dashed border) -->
  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    
    <!-- Order Header -->
    <table width="100%" border="0" cellspacing="0" cellpadding="0" style="margin-bottom: 20px; border-bottom: 1px solid #dee2e6; padding-bottom: 15px;">
      <tr>
        <td style="font-size: 18px; font-weight: bold;">Order #{order_number}</td>
        <td align="right"><span style="background: #e9ecef; padding: 4px 10px; border-radius: 4px; font-size: 11px; font-weight: bold;">CONFIRMED</span></td>
      </tr>
      <tr>
        <td style="font-size: 13px; color: #6c757d; padding-top: 5px;">{order_date}</td>
        <td align="right" style="font-size: 15px; font-weight: bold; padding-top: 5px;">Total: {order_total}</td>
      </tr>
    </table>

    <!-- Items Purchased -->
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Items Purchased</p>
    {order_items_html}

    <!-- Recommendations -->
    <div style="margin-top: 25px; padding-top: 20px; border-top: 1px solid #dee2e6;">
      <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Complete the Collection</p>
      {recommendations_section_html}
    </div>
  </div>

  <!-- CTA Button -->
  <div style="text-align: center; padding: 30px 0;">
    <a href="{accessories_collection_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Explore Accessories
    </a>
  </div>

  <!-- Footer -->
  <div style="text-align: center; padding-top: 20px; font-size: 12px; color: #bbb; border-top: 1px solid #eee;">
    <p><a href="mailto:{support_email}" style="color: #bbb; text-decoration: none;">Contact</a> • <a href="{unsubscribe_url}" style="color: #bbb; text-decoration: none;">Unsubscribe</a></p>
  </div>
</div>
</body>
</html>"""


def get_subject_templates() -> dict:
    """Get subject templates for each brand voice."""
    return {
        "minimal": "Order Confirmed",
        "friendly": "Your order is confirmed! 🎉",
        "professional": "Order Confirmation - #{order_number}",
        "playful": "Woo-hoo! Your order is on its way! 🚀"
    }


def get_ai_prompt_templates() -> list:
    """Get AI prompt templates for Gilded Pen aesthetic."""
    return [
        {
            "brand_voice": "minimal",
            "system_prompt": """You are a concise brand assistant. Use clear, direct language. No fluff. Under 40 words.""",
            "user_template": """Your {product_name} is being prepared. View the curated accessories below that complement your purchase."""
        },
        {
            "brand_voice": "friendly",
            "system_prompt": """You are a warm, helpful brand advocate. Use inviting language. Under 60 words.""",
            "user_template": """We're so excited to get your {product_name} ready for you! While we work on that, check out these perfect pairings we've picked out just for you."""
        },
        {
            "brand_voice": "professional",
            "system_prompt": """You are a sophisticated brand representative. Use formal, polished language. Under 60 words.""",
            "user_template": """We are currently processing your order for the {product_name}. To enhance your experience, we invite you to explore the selected accessories below."""
        },
        {
            "brand_voice": "playful",
            "system_prompt": """You are a fun, energetic brand personality. Use lighthearted and spirited language. Under 60 words.""",
            "user_template": """Great taste! Your {product_name} is getting ready for its big debut. Want to level up? Check out these cool add-ons we found for you!"""
        }
    ]


def update_content_templates():
    """Update content templates with Gilded Pen aesthetic."""

    body_tpl = get_body_template()
    subject_templates = get_subject_templates()

    with engine.connect() as conn:
        print("Updating post_purchase content templates with Gilded Pen aesthetic...")
        
        for brand_voice, subject_tpl in subject_templates.items():
            try:
                # Check if template exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'post_purchase'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": brand_voice})

                existing = result.fetchone()

                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE content_templates
                        SET body_tpl = :body_tpl,
                            subject_tpl = :subject_tpl
                        WHERE campaign_type = 'post_purchase'
                        AND brand_voice = :brand_voice
                    """), {
                        "body_tpl": body_tpl,
                        "subject_tpl": subject_tpl,
                        "brand_voice": brand_voice
                    })
                    print(f"  ✓ Updated post_purchase/{brand_voice}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates 
                        (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('post_purchase', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": brand_voice,
                        "subject_tpl": subject_tpl,
                        "body_tpl": body_tpl
                    })
                    print(f"  ✓ Created post_purchase/{brand_voice}")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with post_purchase/{brand_voice}: {e}")
                conn.rollback()

    print("\n✓ Content templates updated successfully!")


def update_ai_prompt_templates():
    """Update AI prompt templates."""
    
    templates = get_ai_prompt_templates()
    
    with engine.connect() as conn:
        print("\nUpdating AI prompt templates...")
        
        for template in templates:
            try:
                # Check if template exists
                result = conn.execute(text("""
                    SELECT id FROM ai_prompt_templates
                    WHERE campaign_type = 'post_purchase'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})
                
                existing = result.fetchone()
                
                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE ai_prompt_templates
                        SET system_prompt = :system_prompt,
                            user_template = :user_template
                        WHERE campaign_type = 'post_purchase'
                        AND brand_voice = :brand_voice
                    """), {
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"  ✓ Updated post_purchase/{template['brand_voice']} AI prompt")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO ai_prompt_templates (campaign_type, brand_voice, system_prompt, user_template)
                        VALUES ('post_purchase', :brand_voice, :system_prompt, :user_template)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"]
                    })
                    print(f"  ✓ Created post_purchase/{template['brand_voice']} AI prompt")
                
                conn.commit()
                
            except Exception as e:
                print(f"  ✗ Error with post_purchase/{template['brand_voice']}: {e}")
                conn.rollback()
    
    print("\n✓ AI prompt templates updated successfully!")


if __name__ == "__main__":
    update_content_templates()
    update_ai_prompt_templates()
    
    print("\n" + "="*60)
    print("Post-Purchase Gilded Pen Migration Completed!")
    print("="*60)
    print("\nKey improvements:")
    print("  ✓ Order confirmation with CONFIRMED badge")
    print("  ✓ Items purchased section with table layout")
    print("  ✓ Complete the Collection recommendations")
    print("  ✓ Gilded Pen aesthetic styling")
    print("  ✓ Unified flow with checkout abandonment")
