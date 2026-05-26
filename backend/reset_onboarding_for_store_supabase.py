#!/usr/bin/env python3
"""Reset onboarding status for a specific store in Supabase"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Set environment variables for Supabase connection
os.environ['DB_CONNECTION_MODE'] = 'supabase-pooler'

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STORE_ID = '0756ef74-3e16-45f0-93c1-8df9bd8b725e'


def reset_onboarding_for_store():
    """Reset onboarding status for the store"""
    
    try:
        logger.info(f"Connecting to database: {engine.url.host}")
        
        with engine.connect() as conn:
            # First, check if the store exists
            logger.info(f"Checking for store with ID: {STORE_ID}")
            result = conn.execute(
                text("""SELECT id, domain, status, onboarding_complete, onboarding_step 
                        FROM stores 
                        WHERE id = :store_id"""),
                {"store_id": STORE_ID}
            )
            store = result.fetchone()
            
            if not store:
                logger.error(f"❌ Store with ID {STORE_ID} not found!")
                return False
            
            logger.info(f"✓ Found store: {store.id} ({store.domain})")
            logger.info(f"  Current status: {store.status}")
            logger.info(f"  Onboarding complete: {store.onboarding_complete}")
            logger.info(f"  Onboarding step: {store.onboarding_step}")
            
            # Update the store
            logger.info("Resetting onboarding status...")
            result = conn.execute(
                text("""UPDATE stores 
                        SET status = 'active', 
                            onboarding_complete = false, 
                            onboarding_step = NULL, 
                            uninstalled_at = NULL, 
                            checkout_settings_verified_at = NULL,
                            first_sale_recovered = false,
                            first_sale_celebration_shown = false,
                            first_sale_amount = 0,
                            first_sale_customer_name = 'Customer',
                            first_sale_recovery_time = 'Just now',
                            first_sale_campaign = 'Cart Recovery',
                            first_sale_recovered_at = NULL
                        WHERE id = :store_id"""),
                {"store_id": STORE_ID}
            )
            conn.commit()
            
            logger.info(f"✓ Updated {result.rowcount} row(s)")
            
            # Verify the changes
            result = conn.execute(
                text("""SELECT id, domain, status, onboarding_complete, onboarding_step, 
                               checkout_settings_verified_at, uninstalled_at
                        FROM stores
                        WHERE id = :store_id"""),
                {"store_id": STORE_ID}
            )
            
            store = result.fetchone()
            if store:
                logger.info("✅ Updated store data:")
                logger.info(f"  ID: {store.id}")
                logger.info(f"  Domain: {store.domain}")
                logger.info(f"  Status: {store.status}")
                logger.info(f"  Onboarding Complete: {store.onboarding_complete}")
                logger.info(f"  Onboarding Step: {store.onboarding_step}")
                logger.info(f"  Checkout Settings Verified At: {store.checkout_settings_verified_at}")
                logger.info(f"  Uninstalled At: {store.uninstalled_at}")
            
            logger.info("✅ Onboarding reset completed successfully!")
            return True
            
    except Exception as e:
        logger.error(f"❌ Reset failed: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = reset_onboarding_for_store()
    sys.exit(0 if success else 1)
