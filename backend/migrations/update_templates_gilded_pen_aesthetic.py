"""
Migration: Update content_templates with "Gilded Pen" aesthetic

This migration updates checkout abandonment templates with:
1. Table-based product rows ({product_rows})
2. Professional order summary with Subtotal/Shipping/Total breakdown
3. Improved spacing (reduced gap between greeting and AI body)
4. Premium styling with #f8fafc background and white card container

Usage:
    cd yona-marketing/backend
    python migrations/update_templates_gilded_pen_aesthetic.py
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
<body style="background-color: #f8fafc; padding: 40px 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;">
    <div style="max-width: 500px; margin: 0 auto; background-color: #ffffff; border-radius: 16px; overflow: hidden; border: 1px solid #e2e8f0; box-shadow: 0 4px 12px rgba(0,0,0,0.05);">
        
        <div style="text-align: center; padding: 30px 40px 10px 40px;">
            <div style="font-size: 16px; font-weight: 600; color: #1e293b; margin-bottom: 8px;">{store_name}</div>
            <h2 style="margin: 0; color: #1e293b; font-size: 22px; font-weight: 800; letter-spacing: -0.5px;">{greeting_line}</h2>
        </div>

        <div style="padding: 20px 40px 0 40px; font-weight: 600; color: #1e293b; font-size: 15px;">
            Dear {first_name},
        </div>

        <div style="padding: 4px 40px 20px 40px; color: #475569; font-size: 15px; line-height: 1.5;">
            {ai_generated_body}
        </div>

        <div style="margin: 0 40px 25px 40px; padding: 24px; background-color: #f8fafc; border-radius: 12px; border: 1px solid #f1f5f9;">
            <div style="font-size: 13px; font-weight: 700; color: #1e293b; margin-bottom: 20px;">Your Selection</div>
            
            {product_rows}
            
            <div style="margin-top: 16px; border-top: 1px solid #e2e8f0; padding-top: 16px;">
                <table width="100%" style="font-size: 13px; line-height: 2;">
                    <tr>
                        <td style="color: #64748b;">Subtotal</td>
                        <td style="text-align: right; color: #1e293b; font-weight: 600;">{subtotal_value}</td>
                    </tr>
                    <tr>
                        <td style="color: #64748b;">Shipping</td>
                        <td style="text-align: right; color: #64748b;">Calculated at checkout</td>
                    </tr>
                    <tr style="font-size: 16px;">
                        <td style="padding-top: 8px; color: #1e293b; font-weight: 800;">Total (USD)</td>
                        <td style="padding-top: 8px; text-align: right; color: #1e293b; font-weight: 800;">{cart_value}</td>
                    </tr>
                </table>
            </div>
        </div>

        <div style="padding: 0 40px 35px 40px; text-align: center;">
            <a href="{checkout_url}" style="display: inline-block; padding: 14px 35px; background-color: #000000; color: #ffffff; text-decoration: none; border-radius: 50px; font-weight: 700; font-size: 13px; text-transform: uppercase; letter-spacing: 1px;">
                Resume Checkout
            </a>
        </div>

        <div style="padding: 20px 40px; text-align: center; border-top: 1px solid #f1f5f9; background-color: #fcfdfe;">
            <div style="font-size: 12px; color: #94a3b8;">
                <a href="{cart_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">View Cart</a> • 
                <a href="mailto:{support_email}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Contact</a> • 
                <a href="{unsubscribe_url}" style="color: #94a3b8; text-decoration: none; margin: 0 5px;">Unsubscribe</a>
            </div>
        </div>
    </div>
</body>
</html>"""


def get_subject_templates() -> dict:
    """Get subject templates for each brand voice."""
    return {
        "professional": "Complete Your Purchase - Items Reserved",
        "friendly": "You left something in your cart! 💙",
        "minimal": "Your cart is waiting",
        "playful": "Your cart misses you! Come back? 🛒✨"
    }


def get_ai_prompt_templates() -> list:
    """Get AI prompt templates for Gilded Pen aesthetic with direct templates."""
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


def update_ai_prompt_templates():
    """Update AI prompt templates for Gilded Pen aesthetic."""
    
    templates = get_ai_prompt_templates()
    
    with engine.connect() as conn:
        print("\nUpdating AI prompt templates for Gilded Pen aesthetic...")
        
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
    print("\nKey changes:")
    print("  - Reduced word count (50-80 words for conciseness)")
    print("  - Gilded Pen aesthetic (refined, premium tone)")
    print("  - Consistent structure across all brand voices")
    print("  - Focus on quality over urgency")


def update_checkout_abandonment_templates():
    """Update checkout abandonment templates with Gilded Pen aesthetic."""

    body_tpl = get_body_template()
    subject_templates = get_subject_templates()

    with engine.connect() as conn:
        print("Updating checkout_abandonment templates with Gilded Pen aesthetic...")
        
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

    print("\n✓ Checkout abandonment templates updated successfully!")
    print("\nKey changes:")
    print("  - Table-based product rows ({product_rows})")
    print("  - Professional order summary (Subtotal/Shipping/Total)")
    print("  - Improved spacing (reduced gap between greeting and AI body)")
    print("  - Premium Gilded Pen aesthetic styling")


if __name__ == "__main__":
    update_checkout_abandonment_templates()
    update_ai_prompt_templates()
