"""
Migration: Post-Purchase Campaign V1.1 - Tracking and Attribution Tables

This migration creates the necessary tables for:
1. tracking_links - Store metadata for trackable links
2. click_events - Log individual click events
3. attribution_events - Store revenue attribution data
4. post_purchase_settings - Campaign configuration per store

Run this migration to upgrade the database for V1.1 features.
"""

import asyncio
import logging
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# SQL statements for creating tables
CREATE_TRACKING_LINKS_TABLE = """
CREATE TABLE IF NOT EXISTS tracking_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    email_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    campaign_type VARCHAR(50) NOT NULL,
    product_id VARCHAR(255),
    target_url TEXT NOT NULL,
    link_type VARCHAR(50) NOT NULL DEFAULT 'order',
    tracking_token TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    INDEX idx_tracking_links_store_id (store_id),
    INDEX idx_tracking_links_email_id (email_id),
    INDEX idx_tracking_links_customer_id (customer_id),
    INDEX idx_tracking_links_campaign_type (campaign_type),
    INDEX idx_tracking_links_token (tracking_token)
);
"""

CREATE_CLICK_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS click_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tracking_token TEXT NOT NULL,
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    email_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    campaign_type VARCHAR(50) NOT NULL,
    target_url TEXT NOT NULL,
    clicked_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    ip_address INET,
    user_agent TEXT,
    referrer TEXT,
    
    INDEX idx_click_events_store_id (store_id),
    INDEX idx_click_events_customer_id (customer_id),
    INDEX idx_click_events_email_id (email_id),
    INDEX idx_click_events_clicked_at (clicked_at),
    INDEX idx_click_events_token (tracking_token)
);
"""

CREATE_ATTRIBUTION_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS attribution_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    customer_id UUID NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    message_id UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    click_event_id UUID REFERENCES click_events(id) ON DELETE SET NULL,
    order_id VARCHAR(255) NOT NULL,
    order_amount DECIMAL(10, 2) NOT NULL,
    campaign_type VARCHAR(50) NOT NULL,
    attributed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    attribution_window_days INTEGER DEFAULT 7,
    
    INDEX idx_attribution_events_store_id (store_id),
    INDEX idx_attribution_events_customer_id (customer_id),
    INDEX idx_attribution_events_order_id (order_id),
    INDEX idx_attribution_events_attributed_at (attributed_at),
    UNIQUE(store_id, order_id)
);
"""

CREATE_POST_PURCHASE_SETTINGS_TABLE = """
CREATE TABLE IF NOT EXISTS post_purchase_settings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    store_id UUID NOT NULL UNIQUE REFERENCES stores(id) ON DELETE CASCADE,
    enabled BOOLEAN DEFAULT TRUE,
    delay_days INTEGER DEFAULT 1,
    enable_recommendations BOOLEAN DEFAULT TRUE,
    enable_review_cta BOOLEAN DEFAULT TRUE,
    max_recommendations INTEGER DEFAULT 3,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    
    INDEX idx_post_purchase_settings_store_id (store_id)
);
"""

# Drop statements for rollback
DROP_TABLES = [
    "DROP TABLE IF EXISTS attribution_events CASCADE;",
    "DROP TABLE IF EXISTS click_events CASCADE;",
    "DROP TABLE IF EXISTS tracking_links CASCADE;",
    "DROP TABLE IF EXISTS post_purchase_settings CASCADE;"
]


async def run_migration():
    """Run the migration to create V1.1 tables"""
    logger.info("Starting Post-Purchase Campaign V1.1 migration...")
    
    with Session(engine) as session:
        try:
            # Create tracking_links table
            logger.info("Creating tracking_links table...")
            session.execute(text(CREATE_TRACKING_LINKS_TABLE))
            logger.info("✓ tracking_links table created")
            
            # Create click_events table
            logger.info("Creating click_events table...")
            session.execute(text(CREATE_CLICK_EVENTS_TABLE))
            logger.info("✓ click_events table created")
            
            # Create attribution_events table
            logger.info("Creating attribution_events table...")
            session.execute(text(CREATE_ATTRIBUTION_EVENTS_TABLE))
            logger.info("✓ attribution_events table created")
            
            # Create post_purchase_settings table
            logger.info("Creating post_purchase_settings table...")
            session.execute(text(CREATE_POST_PURCHASE_SETTINGS_TABLE))
            logger.info("✓ post_purchase_settings table created")
            
            session.commit()
            logger.info("✅ Migration completed successfully!")
            
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Migration failed: {e}")
            raise


async def rollback_migration():
    """Rollback the migration by dropping tables"""
    logger.info("Rolling back Post-Purchase Campaign V1.1 migration...")
    
    with Session(engine) as session:
        try:
            for drop_stmt in DROP_TABLES:
                logger.info(f"Executing: {drop_stmt[:50]}...")
                session.execute(text(drop_stmt))
            
            session.commit()
            logger.info("✅ Rollback completed successfully!")
            
        except Exception as e:
            session.rollback()
            logger.error(f"❌ Rollback failed: {e}")
            raise


async def verify_migration():
    """Verify that tables were created correctly"""
    logger.info("Verifying migration...")
    
    with Session(engine) as session:
        tables = ['tracking_links', 'click_events', 'attribution_events', 'post_purchase_settings']
        
        for table in tables:
            result = session.execute(
                text("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_name = :table_name
                    );
                """),
                {"table_name": table}
            )
            exists = result.scalar()
            status = "✓" if exists else "✗"
            logger.info(f"{status} Table '{table}' exists: {exists}")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--rollback":
        asyncio.run(rollback_migration())
    elif len(sys.argv) > 1 and sys.argv[1] == "--verify":
        asyncio.run(verify_migration())
    else:
        asyncio.run(run_migration())
        asyncio.run(verify_migration())
