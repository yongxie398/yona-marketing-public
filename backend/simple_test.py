#!/usr/bin/env python3
"""
Simple Database Connection Test
"""

import sys
import os

# Add the app directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy import text

def test_database_connection():
    """Test basic database connectivity"""
    print("Testing database connection...")
    
    try:
        # Test connection
        with engine.connect() as conn:
            result = conn.execute(text("SELECT version()"))
            version = result.fetchone()[0]
            print(f"✓ Database version: {version}")
            
            # Test basic query
            result = conn.execute(text("SELECT current_timestamp"))
            timestamp = result.fetchone()[0]
            print(f"✓ Current timestamp: {timestamp}")
            
            return True
            
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        return False

if __name__ == "__main__":
    if test_database_connection():
        print("\n✅ Database connection test PASSED")
        sys.exit(0)
    else:
        print("\n❌ Database connection test FAILED")
        sys.exit(1)