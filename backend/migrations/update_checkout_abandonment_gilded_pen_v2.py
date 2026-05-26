"""
Migration: Update checkout abandonment templates with Gilded Pen aesthetic v2

This migration updates checkout abandonment templates with:
1. Trust badges (Secure Checkout, Satisfaction Guarantee)
2. Unified 600px max-width design
3. Dashed #f8f9fa card for order summary
4. Security-focused CTA: "Secure My Order Now"
5. Trust-focused AI prompts for all brand voices

Usage:
    cd yona-marketing/backend
    python migrations/update_checkout_abandonment_gilded_pen_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def get_body_template() -> str:
    """Generate the body template with Gilded Pen aesthetic v2."""
    return """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin: 0; padding: 0; background-color: #ffffff;">
<div style="max-width: 600px; margin: 0 auto; font-family: 'Helvetica Neue', Arial, sans-serif; color: #1a1a1a;">
  <div style="text-align: center; padding: 30px 0 20px 0;">
    <p style="text-transform: uppercase; letter-spacing: 3px; font-size: 11px; margin: 0; color: #888;">{store_name}</p>
  </div>

  <div style="padding: 0 20px;">
    <h1 style="font-size: 24px; margin-bottom: 10px; font-weight: 500;">Complete Your Order</h1>
    <p style="font-size: 16px; font-weight: 600;">Hi {first_name},</p>
    <p style="font-size: 15px; color: #333; line-height: 1.6;">{ai_generated_body}</p>
  </div>

  <div style="background-color: #f8f9fa; border: 1px dashed #ced4da; border-radius: 12px; padding: 25px; margin: 20px;">
    <p style="font-size: 11px; font-weight: bold; color: #adb5bd; text-transform: uppercase; margin-bottom: 15px;">Order Summary</p>
    
    {checkout_items_grid}

    <div style="margin-top: 20px; border-top: 1px solid #dee2e6; padding-top: 15px; text-align: right;">
      <p style="font-size: 15px;">Total Reserved: <strong>{checkout_total}</strong></p>
    </div>
  </div>

  <div style="text-align: center; margin-top: -10px; margin-bottom: 20px;">
    <img src="{secure_badge_url}" alt="Secure Checkout" width="120" style="margin: 0 10px;">
    <img src="{guarantee_badge_url}" alt="Satisfaction Guaranteed" width="120" style="margin: 0 10px;">
  </div>

  <div style="text-align: center; padding: 20px 0 40px 0;">
    <a href="{secure_checkout_url}" style="background-color: #000000; color: #ffffff; padding: 18px 45px; text-decoration: none; border-radius: 50px; font-weight: bold; font-size: 13px; text-transform: uppercase; display: inline-block; letter-spacing: 1px;">
      Secure My Order Now
    </a>
  </div>

  <div style="text-align: center; font-size: 11px; color: #bbb; border-top: 1px solid #eee; padding-top: 20px;">
    <p>Sent securely from {store_name}. <br> <a href="{unsubscribe_url}" style="color: #bbb;">Unsubscribe</a></p>
  </div>
</div>
</body>
</html>"""


def get_subject_templates() -> dict:
    """Get subject templates for each brand voice."""
    return {
        "professional": "Complete Your Order - Secure Checkout",
        "friendly": "You're almost there! Complete your order 💙",
        "minimal": "Complete your order",
        "playful": "Don't leave your items behind! 🛒✨"
    }


def get_ai_prompt_templates() -> list:
    """Get AI prompt templates for Gilded Pen aesthetic with trust focus."""
    return [
        {
            "brand_voice": "minimal",
            "system_prompt": """You are an expert conversion copywriter for a premium brand. Write 2 sentences. Your goal is to move the user from 'considering' to 'confirming' their order. Do not include greetings or closings. Focus on trust and the unique value of the craft. Tone: minimal.""",
            "user_template": """It's time to make it official. Your {products_in_cart} are packed and ready. Visit your secure checkout to complete your selection."""
        },
        {
            "brand_voice": "friendly",
            "system_prompt": """You are an expert conversion copywriter for a premium brand. Write 2 sentences. Your goal is to move the user from 'considering' to 'confirming' their order. Do not include greetings or closings. Focus on trust and the unique value of the craft. Tone: friendly.""",
            "user_template": """Hi {first_name}, you're almost there! We've reserved your {products_in_cart} and kept your secure link active. Come back and finish up—we're excited to ship this out to you!"""
        },
        {
            "brand_voice": "professional",
            "system_prompt": """You are an expert conversion copywriter for a premium brand. Write 2 sentences. Your goal is to move the user from 'considering' to 'confirming' their order. Do not include greetings or closings. Focus on trust and the unique value of the craft. Tone: professional.""",
            "user_template": """Your order of {products_in_cart} is currently processing, pending final confirmation. Please complete the secure checkout process to ensure timely fulfillment."""
        },
        {
            "brand_voice": "playful",
            "system_prompt": """You are an expert conversion copywriter for a premium brand. Write 2 sentences. Your goal is to move the user from 'considering' to 'confirming' their order. Do not include greetings or closings. Focus on trust and the unique value of the craft. Tone: playful.""",
            "user_template": """Don't leave these behind! Your {products_in_cart} are waiting patiently. Hop back to your secure checkout and let's get this show on the road!"""
        }
    ]


def update_content_templates():
    """Update content templates with Gilded Pen aesthetic v2."""

    body_tpl = get_body_template()
    subject_templates = get_subject_templates()

    with engine.connect() as conn:
        print("Updating checkout_abandonment content templates with Gilded Pen aesthetic v2...")
        
        for brand_voice, subject_tpl in subject_templates.items():
            try:
                # Check if template exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'checkout_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": brand_voice})

                existing = result.fetchone()

                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE content_templates
                        SET body_tpl = :body_tpl,
                            subject_tpl = :subject_tpl
                        WHERE campaign_type = 'checkout_abandonment'
                        AND brand_voice = :brand_voice
                    """), {
                        "body_tpl": body_tpl,
                        "subject_tpl": subject_tpl,
                        "brand_voice": brand_voice
                    })
                    print(f"  ✓ Updated checkout_abandonment/{brand_voice}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates 
                        (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('checkout_abandonment', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": brand_voice,
                        "subject_tpl": subject_tpl,
                        "body_tpl": body_tpl
                    })
                    print(f"  ✓ Created checkout_abandonment/{brand_voice}")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with checkout_abandonment/{brand_voice}: {e}")
                conn.rollback()

    print("\n✓ Content templates updated successfully!")


def update_ai_prompt_templates():
    """Update AI prompt templates with trust-focused messaging."""
    
    templates = get_ai_prompt_templates()
    
    with engine.connect() as conn:
        print("\nUpdating AI prompt templates with trust-focused messaging...")
        
        for template in templates:
            try:
                # Check if template exists
                result = conn.execute(text("""
                    SELECT id FROM ai_prompt_templates
                    WHERE campaign_type = 'checkout_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})
                
                existing = result.fetchone()
                
                if existing:
                    # Update existing template
                    conn.execute(text("""
                        UPDATE ai_prompt_templates
                        SET system_prompt = :system_prompt,
                            user_template = :user_template
                        WHERE campaign_type = 'checkout_abandonment'
                        AND brand_voice = :brand_voice
                    """), {
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"  ✓ Updated checkout_abandonment/{template['brand_voice']} AI prompt")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO ai_prompt_templates (campaign_type, brand_voice, system_prompt, user_template)
                        VALUES ('checkout_abandonment', :brand_voice, :system_prompt, :user_template)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"]
                    })
                    print(f"  ✓ Created checkout_abandonment/{template['brand_voice']} AI prompt")
                
                conn.commit()
                
            except Exception as e:
                print(f"  ✗ Error with checkout_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()
    
    print("\n✓ AI prompt templates updated successfully!")


if __name__ == "__main__":
    update_content_templates()
    update_ai_prompt_templates()
    
    print("\n" + "="*60)
    print("Gilded Pen Aesthetic v2 Migration Completed!")
    print("="*60)
    print("\nKey improvements:")
    print("  ✓ Trust badges (Secure Checkout, Satisfaction Guarantee)")
    print("  ✓ Unified 600px max-width design")
    print("  ✓ Dashed #f8f9fa card for order summary")
    print("  ✓ Security-focused CTA: 'Secure My Order Now'")
    print("  ✓ Trust-focused AI prompts for all brand voices")
    print("  ✓ Mobile-first responsive design")
