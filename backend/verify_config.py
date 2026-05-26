#!/usr/bin/env python3
"""
Configuration Verification Script

This script verifies that your OpenAI API key is properly configured
and accessible to the application.
"""

import os
import sys
from pathlib import Path

# Add the backend directory to the Python path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

def verify_configuration():
    """Verify OpenAI API key configuration"""
    print("=== Configuration Verification ===")
    
    # Load environment variables from .env file
    env_path = backend_path / ".env"
    if env_path.exists():
        print(f"✅ Found .env file at: {env_path}")
        # Load the .env file manually to check its contents
        with open(env_path, 'r') as f:
            env_content = f.read()
            if 'OPENAI_API_KEY=sk-' in env_content:
                print("✅ OPENAI_API_KEY found in .env file")
            else:
                print("⚠️  OPENAI_API_KEY not found or not properly formatted in .env file")
    else:
        print(f"❌ .env file not found at: {env_path}")
        return False
    
    # Check environment variables directly
    openai_key_env = os.getenv("OPENAI_API_KEY")
    if openai_key_env:
        print(f"OPENAI_API_KEY from environment: {openai_key_env[:10] + '...' if len(openai_key_env) > 10 else openai_key_env}")
    else:
        print("OPENAI_API_KEY from environment: None")
    
    # Check through settings
    try:
        from app.core.config import settings
        openai_key_settings = settings.OPENAI_API_KEY
        if openai_key_settings:
            print(f"OPENAI_API_KEY from settings: {openai_key_settings[:10] + '...' if len(openai_key_settings) > 10 else openai_key_settings}")
        else:
            print("OPENAI_API_KEY from settings: None")
        
        if openai_key_settings and not openai_key_settings.startswith("sk-your-openai-api-key-here"):
            print("✅ Configuration is correctly set up!")
            print("✅ Your OpenAI API key is ready to use")
            return True
        else:
            print("❌ Configuration issue detected")
            print("Please make sure to replace 'sk-your-openai-api-key-here' with your actual OpenAI API key in the .env file")
            return False
            
    except Exception as e:
        print(f"❌ Error accessing settings: {e}")
        return False

if __name__ == "__main__":
    success = verify_configuration()
    sys.exit(0 if success else 1)