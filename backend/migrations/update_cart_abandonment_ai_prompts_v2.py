#!/usr/bin/env python3
"""
Migration: Update cart abandonment AI prompt templates to V2

This migration updates the ai_prompt_templates for cart_abandonment campaign
to use goal-oriented prompting with stricter guidelines and brand voice focus.

Usage:
    cd yona-marketing/backend
    python migrations/update_cart_abandonment_ai_prompts_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_cart_abandonment_ai_prompts_v2():
    """Update cart abandonment AI prompt templates with improved V2 version."""

    # Common system prompt for all brand voices
    common_system_prompt = """You are an expert e-commerce copywriter. Write 2-3 sentences. Do NOT include greetings or closings. Focus ONLY on the body copy. Tone: {brand_voice}. No markdown. No subject lines."""

    templates = [
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "professional",
            "system_prompt": common_system_prompt,
            "user_template": """Acknowledge the {products_in_cart} in their cart. Offer assistance if they have questions about quality or specifications. Keep it sophisticated."""
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "friendly",
            "system_prompt": common_system_prompt,
            "user_template": """Warmly remind them they left something behind. Tell them we've saved their {products_in_cart} so they don't have to search for them again."""
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "minimal",
            "system_prompt": common_system_prompt,
            "user_template": """Direct and clear. Your cart is waiting. The {products_in_cart} are ready for checkout."""
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "playful",
            "system_prompt": common_system_prompt,
            "user_template": """Use a light hook like 'Your cart misses you!' or 'Don't let these get away.' Focus on the excitement of receiving {products_in_cart}."""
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

        print("\n✅ Cart abandonment V2 AI prompt templates updated successfully!")
        print("   - System prompts now enforce: no greetings, no closings, no markdown")
        print("   - User templates are goal-oriented for each brand voice")
        print("   - Focus on overcoming friction (shipping, quality, ease of use)")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    update_cart_abandonment_ai_prompts_v2()
