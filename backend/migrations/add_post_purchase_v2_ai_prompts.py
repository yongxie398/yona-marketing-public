#!/usr/bin/env python3
"""Add post_purchase V2 AI prompt templates with 4 brand voices"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_post_purchase_v2_ai_prompts():
    """Add post_purchase V2 templates for 4 brand voices: minimal, friendly, professional, playful"""

    templates = [
        {
            "campaign_type": "post_purchase",
            "brand_voice": "minimal",
            "system_prompt": """You are a concise brand assistant. Use clear, direct language. No fluff. Under 40 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hi, Hello, Hey)
- Subject line
- Closing (Best regards, Thanks)
- Signature or name
- Markdown formatting (**bold**, *italic*, # headers)

Write in plain text only.""",
            "user_template": """Your {product_name} is being prepared. View the curated accessories below that complement your purchase."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "friendly",
            "system_prompt": """You are a warm, helpful brand advocate. Use inviting language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hi, Hello, Hey)
- Subject line
- Closing (Best regards, Thanks, Cheers)
- Signature or name
- Markdown formatting

Write in plain text only.""",
            "user_template": """We're so excited to get your {product_name} ready for you! While we work on that, check out these perfect pairings we've picked out just for you."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "professional",
            "system_prompt": """You are a sophisticated brand representative. Use formal, polished language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Dear, Hello)
- Subject line
- Closing (Sincerely, Best regards)
- Signature or name
- Markdown formatting

Write in plain text only.""",
            "user_template": """We are currently processing your order for the {product_name}. To enhance your experience, we invite you to explore the selected accessories below."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "playful",
            "system_prompt": """You are a fun, energetic brand personality. Use lighthearted and spirited language. Under 60 words.

IMPORTANT: Write ONLY the bridge paragraph. Do NOT include:
- Greeting (Hey, What's up)
- Subject line
- Closing (Catch ya later, Peace out)
- Signature or name
- Markdown formatting

Write in plain text only.""",
            "user_template": """Great taste! Your {product_name} is getting ready for its big debut. Want to level up? Check out these cool add-ons we found for you!"""
        }
    ]

    try:
        with engine.connect() as conn:
            for template in templates:
                # Check if template already exists
                result = conn.execute(text("""
                    SELECT id FROM ai_prompt_templates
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
                        UPDATE ai_prompt_templates
                        SET system_prompt = :system_prompt,
                            user_template = :user_template,
                            updated_at = NOW()
                        WHERE id = :id
                    """), {
                        "id": existing[0],
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"]
                    })
                    print(f"✓ Updated {template['campaign_type']} - {template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO ai_prompt_templates
                        (id, campaign_type, brand_voice, system_prompt, user_template, created_at, updated_at)
                        VALUES (gen_random_uuid(), :campaign_type, :brand_voice, :system_prompt, :user_template, NOW(), NOW())
                    """), template)
                    print(f"✓ Added {template['campaign_type']} - {template['brand_voice']}")

                conn.commit()

        print("\n✅ Post-purchase V2 AI prompt templates added successfully!")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    add_post_purchase_v2_ai_prompts()
