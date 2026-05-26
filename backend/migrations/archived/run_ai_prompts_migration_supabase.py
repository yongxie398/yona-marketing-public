"""
Run AI prompt templates migration to Supabase

Usage:
    cd yona-marketing/backend
    python migrations/run_ai_prompts_migration_supabase.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import create_engine, text

# Supabase connection details from .env.production
SUPABASE_DB_USER = "postgres.ivvqghlnnrxqcvqzslum"
SUPABASE_DB_PASSWORD = "S9NWRp+WqxkeVa?"
SUPABASE_DB_HOST = "aws-1-us-east-1.pooler.supabase.com"
SUPABASE_DB_PORT = "6543"
SUPABASE_DB_NAME = "postgres"

# Build connection string
DATABASE_URL = f"postgresql://{SUPABASE_DB_USER}:{SUPABASE_DB_PASSWORD}@{SUPABASE_DB_HOST}:{SUPABASE_DB_PORT}/{SUPABASE_DB_NAME}"

def run_migration():
    """Run AI prompt templates migration to Supabase."""
    
    print("Connecting to Supabase...")
    engine = create_engine(DATABASE_URL)
    
    # Test connection
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            if result.fetchone():
                print("✓ Connected to Supabase successfully")
    except Exception as e:
        print(f"✗ Failed to connect to Supabase: {e}")
        return
    
    # AI prompt templates for checkout abandonment
    templates = [
        {
            "brand_voice": "friendly",
            "system_prompt": """You are a friendly email copywriter. Write in a warm, conversational tone.
Use casual language. Be helpful but not pushy. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s) of the email. Do NOT include greeting (Hi, Hello) or closing (Cheers, Best regards).
The template already has: Hi {customer_name}, at the start and Cheers, The Team at the end.

Focus on:
- Acknowledging they were close to completing their purchase
- Offering help if they had any issues
- Being supportive, not pushy""",
            "user_template": """Write the middle content for a checkout abandonment email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Cart items: {cart_items}
- They started checkout but didn't complete

Write ONLY the middle content (2-3 sentences):
1. Acknowledge they were close to completing
2. Offer help or ask if they had any issues
3. Encourage them to complete without being pushy

Example: "You were just one step away from getting your awesome items! If you ran into any trouble during checkout or have questions, we're here to help make it easy for you."

Requirements:
- NO greeting (Hi, Hello)
- NO closing (Cheers, Best regards, Thanks)
- Plain text only, no markdown
- Keep it friendly and helpful"""
        },
        {
            "brand_voice": "professional",
            "system_prompt": """You are a professional email copywriter. Write in a formal, business-like tone.
Be respectful and concise. Avoid emojis. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s) of the email. Do NOT include greeting (Dear, Hello) or closing (Best regards, Sincerely).
The template already has: Dear Valued Customer, at the start and Best regards, Customer Service Team at the end.

Focus on:
- Acknowledging they started the checkout process
- Offering assistance with any issues
- Maintaining professionalism""",
            "user_template": """Write the middle content for a checkout abandonment email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Cart items: {cart_items}
- They began checkout but didn't complete their purchase

Write ONLY the middle content (2-3 sentences):
1. Acknowledge they started checkout
2. Offer help with any technical issues or questions
3. Mention items are still available

Example: "We noticed you began the checkout process but didn't complete your purchase. If you experienced any technical difficulties or have questions about your order, our customer service team is ready to assist you. Your selected items are still reserved for you."

Requirements:
- NO greeting (Dear, Hello)
- NO closing (Best regards, Sincerely)
- Plain text only, no markdown
- Professional and helpful tone"""
        },
        {
            "brand_voice": "playful",
            "system_prompt": """You are a creative, fun email copywriter. Write in an energetic, playful tone.
Use emojis and creative language. Keep it under 100 words.

IMPORTANT: Write ONLY the middle paragraph(s) of the email. Do NOT include greeting (Hey, Hi) or closing (Stay awesome, Cheers).
The template already has: Hey there! at the start and Stay awesome! The Fun Fitness Crew at the end.

Focus on:
- Making it fun that they were "so close"
- Using humor to encourage completion
- Keeping it light and energetic""",
            "user_template": """Write the middle content for a checkout abandonment email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Cart items: {cart_items}
- They were one step away from completing

Write ONLY the middle content (2-3 sentences):
1. Playfully mention they were so close
2. Use humor or fun language to encourage completion
3. Make it sound exciting

Example: "You were just one step away from making these awesome items yours! 🎉 Don't leave them hanging now — they're practically begging to come home with you! 😄"

Requirements:
- NO greeting (Hey, Hi, Hello)
- NO closing (Stay awesome, Cheers, Thanks)
- Use emojis
- Plain text only, no markdown
- Fun and energetic tone"""
        },
        {
            "brand_voice": "minimal",
            "system_prompt": """You are a concise email copywriter. Write in a minimal, direct tone.
Short sentences. No fluff. Keep it under 50 words.

IMPORTANT: Write ONLY the middle content. Do NOT include greeting or closing.
The template already has greeting and closing.

Focus on:
- Briefly stating checkout was not completed
- Direct call to action""",
            "user_template": """Write the middle content for a checkout abandonment email.

Context:
- Customer: {customer_name}
- Store: {store_name}
- Cart items: {cart_items}
- Checkout was started but not completed

Write ONLY the middle content (1-2 sentences):
1. Briefly state checkout wasn't completed
2. Direct them to complete

Example: "Your checkout was not completed. Complete your purchase now."

Requirements:
- NO greeting
- NO closing
- Plain text only
- Maximum 2 sentences
- Direct and minimal"""
        }
    ]
    
    print("\nRunning migration...")
    
    with engine.connect() as conn:
        for template in templates:
            try:
                # Check if template already exists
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
                    print(f"✓ Updated checkout_abandonment/{template['brand_voice']} AI prompt")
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
                    print(f"✓ Created checkout_abandonment/{template['brand_voice']} AI prompt")
                
                conn.commit()
                
            except Exception as e:
                print(f"✗ Error with checkout_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()
    
    print("\n✓ Supabase AI prompt templates migration completed!")


if __name__ == "__main__":
    run_migration()
