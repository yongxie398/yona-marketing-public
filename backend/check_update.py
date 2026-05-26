import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy import text

with engine.connect() as conn:
    # Simulate what the API does
    domain = 'yona-prod.myshopify.com'
    
    # First, check existing store
    existing_result = conn.execute(
        text("SELECT id, name, access_token, hmac_secret, onboarding_step FROM stores WHERE domain = :domain LIMIT 1"),
        {"domain": domain}
    )
    existing = existing_result.fetchone()
    print(f"Before UPDATE - ID: {existing[0]}, onboarding_step: {existing[4]}")
    
    # Now do the UPDATE with RETURNING (similar to what the API does)
    update_result = conn.execute(
        text("""
            UPDATE stores SET
                config_updated_at = NOW()
            WHERE id = :store_id
            RETURNING id, tenant_id, platform, platform_store_id, domain, currency, brand_tone, status, frequency_caps, paused, installed_at, created_at, name, access_token, hmac_secret, config_updated_at, onboarding_complete, onboarding_step
        """),
        {"store_id": existing[0]}
    )
    
    row = update_result.fetchone()
    print(f"After UPDATE RETURNING - Row length: {len(row)}")
    print(f"Index 16 (onboarding_complete): {row[16]}")
    print(f"Index 17 (onboarding_step): {row[17] if len(row) > 17 else 'N/A'}")
    print(f"Type of index 17: {type(row[17]) if len(row) > 17 else 'N/A'}")
