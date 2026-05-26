#!/usr/bin/env python3
"""
Migration: Update browse abandonment AI prompt templates to V2

This migration updates the ai_prompt_templates for browse_abandonment campaign
to use browse-specific prompts that focus on "recalling an interest" rather than
"selling a cart". This fixes the logic gap where browse abandonment was using
cart abandonment messaging.

Key improvements:
- Browse-specific user templates for all 4 brand voices
- Focus on the viewed product, not cart items
- Softer, more aspirational tone appropriate for browse context

Usage:
    cd yona-marketing/backend
    python migrations/update_browse_abandonment_ai_prompts_v2.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def update_browse_abandonment_ai_prompts_v2():
    """Update browse abandonment AI prompt templates with improved V2 version."""

    # Common system prompt for all brand voices
    common_system_prompt = """You are an expert e-commerce copywriter. Write 2-3 sentences. Do NOT include greetings or closings. Focus ONLY on the body copy. Tone: {brand_voice}. No markdown. No subject lines."""

    templates = [
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "professional",
            "system_prompt": common_system_prompt,
            "user_template": """Acknowledge their interest in {product_name}. Mention our commitment to quality and offer to answer any professional inquiries they have about the specifications."""
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "friendly",
            "system_prompt": common_system_prompt,
            "user_template": """Mention you saw them checking out {product_name}. It's one of our favorites too! Remind them where to find it if they want to take another peek."""
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "minimal",
            "system_prompt": common_system_prompt,
            "user_template": """Concise. You recently viewed {product_name}. We thought you might want to see it again. The link is below."""
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "playful",
            "system_prompt": common_system_prompt,
            "user_template": """Your {product_name} called—it misses you! We noticed you two hitting it off. Want to see it one more time?"""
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

        print("\n✅ Browse abandonment V2 AI prompt templates updated successfully!")
        print("   - System prompts enforce: no greetings, no closings, no markdown")
        print("   - User templates are browse-specific (not cart-focused)")
        print("   - Focus on recalling interest in viewed product")
        print("   - All 4 brand voices: Professional, Friendly, Minimal, Playful")

    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    update_browse_abandonment_ai_prompts_v2()
