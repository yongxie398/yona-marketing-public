"""
Run cart abandonment template migration on Supabase production database.

Usage:
    cd yona-marketing/backend
    python migrations/run_migration_on_supabase.py
"""

import sys
import os

# Set production environment
os.environ["ENVIRONMENT"] = "production"
os.environ["DB_CONNECTION_MODE"] = "supabase-pooler"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.core.config import settings
from sqlalchemy import create_engine, text


def get_supabase_database_url():
    """Build Supabase database URL from config."""
    if settings.DB_CONNECTION_MODE == "supabase-pooler":
        return f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}@{settings.SUPABASE_DB_HOST}:{settings.SUPABASE_DB_PORT}/{settings.SUPABASE_DB_NAME}"
    elif settings.DB_CONNECTION_MODE == "supabase-direct":
        return f"postgresql://{settings.SUPABASE_DB_USER}:{settings.SUPABASE_DB_PASSWORD}@{settings.SUPABASE_DB_HOST}:5432/{settings.SUPABASE_DB_NAME}"
    else:
        return settings.DATABASE_URL


def run_migration():
    """Run the cart abandonment template migration on Supabase."""
    
    db_url = get_supabase_database_url()
    print(f"Connecting to Supabase database...")
    print(f"Host: {settings.SUPABASE_DB_HOST}")
    print(f"Database: {settings.SUPABASE_DB_NAME}")
    print(f"User: {settings.SUPABASE_DB_USER}")
    
    # Create engine
    engine = create_engine(db_url, echo=True)
    
    # Define updated templates with {product_images_section} placeholder
    updated_templates = [
        {
            "brand_voice": "friendly",
