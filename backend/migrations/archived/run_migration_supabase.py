"""
Run migration to Supabase database

Usage:
    cd yona-marketing/backend
    python migrations/run_migration_supabase.py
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
    """Run checkout abandonment templates migration to Supabase."""
    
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
    
    # Checkout abandonment templates
    templates = [
        {
            "brand_voice": "friendly",
            "subject_tpl": "You were so close, {customer_name}! Need any help? 👋",
            "body_tpl": """Hi {customer_name},

You were so close to completing your purchase! We noticed you started checkout but didn't quite finish.

{ai_generated_body}

{product_images_section}

If you had any trouble or have questions, just reply to this email. We're here to help!

Cheers,
The Team"""
        },
        {
            "brand_voice": "professional",
            "subject_tpl": "Complete Your Purchase - We're Here to Help",
            "body_tpl": """Dear Valued Customer,

We noticed you began the checkout process but didn't complete your purchase.

{ai_generated_body}

{product_images_section}

These items are still available. If you experienced any issues during checkout or have questions, please don't hesitate to contact us.

[Complete Order]

Best regards,
Customer Service Team"""
        },
        {
            "brand_voice": "playful",
            "subject_tpl": "So close! Your items are waiting 🛒✨",
            "body_tpl": """Hey there!

You were just one step away from making these awesome items yours! 🎉

{ai_generated_body}

{product_images_section}

Don't let them slip away — they're practically begging to come home with you! 😄

[Complete My Purchase]

Stay awesome!
✨ The Fun Fitness Crew"""
        },
        {
            "brand_voice": "minimal",
            "subject_tpl": "Complete your purchase",
            "body_tpl": """Your checkout was not completed.

{ai_generated_body}

{product_images_section}

[Complete Purchase]

Need help? Reply to this email."""
        }
    ]
    
    print("\nRunning migration...")
    
    with engine.connect() as conn:
        for template in templates:
            try:
                # Check if template already exists
                result = conn.execute(text("""
                    SELECT id FROM content_templates
                    WHERE campaign_type = 'checkout_abandonment'
                    AND brand_voice = :brand_voice
                """), {"brand_voice": template["brand_voice"]})
                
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
                        "body_tpl": template["body_tpl"],
                        "subject_tpl": template["subject_tpl"],
                        "brand_voice": template["brand_voice"]
                    })
                    print(f"✓ Updated checkout_abandonment/{template['brand_voice']} template")
                else:
                    # Insert new template
                    conn.execute(text("""
                        INSERT INTO content_templates (campaign_type, brand_voice, subject_tpl, body_tpl)
                        VALUES ('checkout_abandonment', :brand_voice, :subject_tpl, :body_tpl)
                    """), {
                        "brand_voice": template["brand_voice"],
                        "subject_tpl": template["subject_tpl"],
                        "body_tpl": template["body_tpl"]
                    })
                    print(f"✓ Created checkout_abandonment/{template['brand_voice']} template")
                
                conn.commit()
                
            except Exception as e:
                print(f"✗ Error with checkout_abandonment/{template['brand_voice']}: {e}")
                conn.rollback()
    
    print("\n✓ Supabase migration completed!")


if __name__ == "__main__":
    run_migration()
