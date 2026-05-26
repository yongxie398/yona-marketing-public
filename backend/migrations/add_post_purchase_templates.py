#!/usr/bin/env python3
"""Add post_purchase prompt templates to ai_prompt_templates table"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_post_purchase_templates():
    """Add post_purchase templates for different brand voices"""
    
    templates = [
        {
            "campaign_type": "post_purchase",
            "brand_voice": "friendly",
            "system_prompt": """You are a friendly email copywriter. Write in a warm, conversational tone.
Be appreciative and helpful. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s). Do NOT include:
- Greeting (Hi, Hello, Hey)
- Subject line
- Closing (Best regards, Thanks, Cheers)
- Signature or name
- Markdown formatting (**bold**, ### headers, --- dividers)

Write in plain text only.""",
            "user_template": """Write the middle content for a post-purchase follow-up email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Recent purchase: {product_name}

Write ONLY the middle content (2-3 sentences):
1. Express gratitude for their purchase
2. Suggest a complementary product OR ask for feedback
3. Offer help if they need anything

Keep it warm, friendly, and concise. No greetings or closings."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "professional",
            "system_prompt": """You are a professional email copywriter. Write in a formal, business-like tone.
Be respectful and appreciative. Avoid emojis. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s). Do NOT include:
- Greeting (Dear, Hello)
- Subject line
- Closing (Sincerely, Best regards)
- Signature or name
- Markdown formatting

Write in plain text only.""",
            "user_template": """Write the middle content for a post-purchase follow-up email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Recent purchase: {product_name}

Write ONLY the middle content (2-3 sentences):
1. Thank them for their business
2. Mention related products or request feedback
3. Provide customer service contact info

Keep it professional and concise. No greetings or closings."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "playful",
            "system_prompt": """You are a creative, fun email copywriter. Write in an energetic, playful tone.
Use emojis sparingly. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s). Do NOT include:
- Greeting (Hey, Hi there, What's up)
- Subject line
- Closing (Catch ya later, Peace out)
- Signature or name
- Markdown formatting

Write in plain text only.""",
            "user_template": """Write the middle content for a post-purchase follow-up email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Recent purchase: {product_name}

Write ONLY the middle content (2-3 sentences):
1. Show excitement about their purchase
2. Suggest something fun that goes with it OR ask how they like it
3. Keep the energy high and friendly

Keep it playful and fun. No greetings or closings."""
        },
        {
            "campaign_type": "post_purchase",
            "brand_voice": "minimal",
            "system_prompt": """You are a concise email copywriter. Write in a minimal, direct tone.
Short sentences. No fluff. Keep it under 50 words.

IMPORTANT: Write ONLY the middle content. Do NOT include:
- Greeting
- Subject line
- Closing
- Signature
- Markdown formatting

Write in plain text only.""",
            "user_template": """Write the middle content for a post-purchase follow-up email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Recent purchase: {product_name}

Write ONLY the middle content (1-2 sentences):
1. Thank them briefly
2. Suggest one related item

Keep it extremely brief. No greetings or closings."""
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
        
        print("\n✅ Post-purchase templates added successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise


if __name__ == "__main__":
    add_post_purchase_templates()
