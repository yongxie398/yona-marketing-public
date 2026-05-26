#!/usr/bin/env python3
"""
Test script to check Pydantic settings loading
"""

import os
from dotenv import load_dotenv
from pathlib import Path

def test_config_loading():
    """Test Pydantic settings loading"""
    print("=" * 60)
    print("Pydantic Settings Test")
    print("=" * 60)
    
    # Load .env file manually first
    env_path = Path(__file__).parent / ".env"
    print(f"Loading .env from: {env_path}")
    load_dotenv(env_path)
    
    # Check environment variables after loading
    print("\nEnvironment variables after dotenv.load_dotenv():")
    aws_vars = ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_REGION', 'EMAIL_PROVIDER']
    for var in aws_vars:
        value = os.getenv(var)
        if value:
            print(f"{var}: {value[:10]}..." if len(value) > 10 else f"{var}: {value}")
        else:
            print(f"{var}: NOT SET")
    
    # Now test Pydantic settings
    print("\nTesting Pydantic settings:")
    try:
        from app.core.config import settings
        print(f"EMAIL_PROVIDER from settings: {settings.EMAIL_PROVIDER}")
        print(f"AWS_ACCESS_KEY_ID from settings: {'SET' if settings.AWS_ACCESS_KEY_ID else 'NOT SET'}")
        print(f"AWS_SECRET_ACCESS_KEY from settings: {'SET' if settings.AWS_SECRET_ACCESS_KEY else 'NOT SET'}")
        print(f"AWS_REGION from settings: {settings.AWS_REGION}")
        
        # Check if the values match
        if settings.AWS_ACCESS_KEY_ID and settings.AWS_ACCESS_KEY_ID == os.getenv('AWS_ACCESS_KEY_ID'):
            print("✅ AWS_ACCESS_KEY_ID matches environment variable")
        else:
            print("❌ AWS_ACCESS_KEY_ID does not match environment variable")
            
        if settings.AWS_SECRET_ACCESS_KEY and settings.AWS_SECRET_ACCESS_KEY == os.getenv('AWS_SECRET_ACCESS_KEY'):
            print("✅ AWS_SECRET_ACCESS_KEY matches environment variable")
        else:
            print("❌ AWS_SECRET_ACCESS_KEY does not match environment variable")
            
    except Exception as e:
        print(f"❌ Error loading settings: {e}")

if __name__ == "__main__":
    test_config_loading()