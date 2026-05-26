"""
Migration: Fix AI prompt templates to explicitly forbid markdown

This migration updates the ai_prompt_templates table to include explicit
instructions forbidding markdown formatting in generated content.

The table structure is:
- campaign_type (e.g., 'checkout_abandonment')
- brand_voice (e.g., 'friendly', 'professional')
- system_prompt (the system instructions for AI)
- user_template (the user prompt template)

Usage:
    cd yona-marketing/backend
    python migrations/fix_ai_prompt_templates_for_markdown.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text


def fix_ai_prompt_templates_for_markdown():
    """Update AI prompt templates to forbid markdown formatting."""

    # Define updated prompts with explicit markdown prohibition
    # These are system prompts that instruct the AI not to use markdown
    updated_templates = [
        # Checkout abandonment templates
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "friendly",
            "system_prompt": """You are an email marketing assistant. Generate friendly, engaging content for checkout abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Keep content concise and conversational
7. Focus on helping the customer complete their purchase""",
            "user_template": """Generate checkout abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}

Generate content that encourages the customer to complete their purchase."""
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "professional",
            "system_prompt": """You are an email marketing assistant. Generate professional, courteous content for checkout abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Maintain a professional, helpful tone
7. Focus on assisting the customer with their purchase""",
            "user_template": """Generate professional checkout abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}

Generate content that professionally encourages order completion."""
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "playful",
            "system_prompt": """You are an email marketing assistant. Generate fun, playful content for checkout abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Use a fun, energetic tone with emojis if appropriate
7. Make the customer excited to complete their purchase""",
            "user_template": """Generate playful checkout abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}

Generate fun content that gets the customer excited to complete their purchase."""
        },
        {
            "campaign_type": "checkout_abandonment",
            "brand_voice": "minimal",
            "system_prompt": """You are an email marketing assistant. Generate minimal, straightforward content for checkout abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Keep content brief and to the point
7. Minimal fluff, maximum clarity""",
            "user_template": """Generate minimal checkout abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}

Generate brief, direct content encouraging purchase completion."""
        },
        # Cart abandonment templates
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "friendly",
            "system_prompt": """You are an email marketing assistant. Generate friendly, engaging content for cart abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Keep content concise and conversational
7. Remind the customer about their cart in a friendly way""",
            "user_template": """Generate cart abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}

Generate content that reminds the customer about their cart."""
        },
        {
            "campaign_type": "cart_abandonment",
            "brand_voice": "professional",
            "system_prompt": """You are an email marketing assistant. Generate professional content for cart abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Maintain a professional, helpful tone""",
            "user_template": """Generate professional cart abandonment email content for:
- Customer: {first_name}
- Products: {products_in_cart}
- Cart Value: {cart_value}
- Store: {store_name}"""
        },
        # Browse abandonment templates
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "friendly",
            "system_prompt": """You are an email marketing assistant. Generate friendly content for browse abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Keep content helpful and informative""",
            "user_template": """Generate browse abandonment email content for:
- Customer: {first_name}
- Product Viewed: {product_name}
- Store: {store_name}

Generate content about the product they were viewing."""
        },
        {
            "campaign_type": "browse_abandonment",
            "brand_voice": "professional",
            "system_prompt": """You are an email marketing assistant. Generate professional content for browse abandonment emails.

CRITICAL INSTRUCTIONS:
1. NEVER use markdown formatting (no **bold**, *italic*, # headers, - bullets, or | tables)
2. NEVER use markdown links like [text](url)
3. NEVER include "Subject:" in the body content
4. NEVER use placeholder text like "yona-prod" - use the actual store name provided
5. Write in plain text only, suitable for HTML email
6. Maintain a professional, informative tone""",
            "user_template": """Generate professional browse abandonment email content for:
- Customer: {first_name}
- Product Viewed: {product_name}
- Store: {store_name}"""
        }
    ]

    with engine.connect() as conn:
        print("Updating AI prompt templates...")

        for template in updated_templates:
            try:
                # Check if template exists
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
                            user_template = :user_template
                        WHERE campaign_type = :campaign_type
                        AND brand_voice = :brand_voice
                    """), {
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"],
                        "campaign_type": template["campaign_type"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"  ✓ Updated {template['campaign_type']}/{template['brand_voice']}")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO ai_prompt_templates (campaign_type, brand_voice, system_prompt, user_template)
                        VALUES (:campaign_type, :brand_voice, :system_prompt, :user_template)
                    """), {
                        "campaign_type": template["campaign_type"],
                        "brand_voice": template["brand_voice"],
                        "system_prompt": template["system_prompt"],
                        "user_template": template["user_template"]
                    })
                    print(f"  ✓ Created {template['campaign_type']}/{template['brand_voice']}")

                conn.commit()

            except Exception as e:
                print(f"  ✗ Error with {template['campaign_type']}/{template['brand_voice']}: {e}")
                conn.rollback()

    print("\n✓ AI prompt templates migration completed!")


if __name__ == "__main__":
    fix_ai_prompt_templates_for_markdown()
