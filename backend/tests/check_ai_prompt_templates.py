"""Check AI prompt templates structure."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text

def check_ai_templates():
    with engine.connect() as conn:
        # Check cart_abandonment AI prompt templates
        result = conn.execute(text("""
            SELECT campaign_type, brand_voice, system_prompt, user_template 
            FROM ai_prompt_templates
            WHERE campaign_type = 'cart_abandonment'
            ORDER BY brand_voice
        """))
        
        print("=== CART_ABANDONMENT AI PROMPT TEMPLATES ===")
        for row in result:
            campaign_type, brand_voice, system_prompt, user_template = row
            print(f"\n--- {brand_voice} ---")
            print(f"System Prompt (first 200 chars): {system_prompt[:200] if system_prompt else 'N/A'}...")
            print(f"User Template (first 200 chars): {user_template[:200] if user_template else 'N/A'}...")

check_ai_templates()
