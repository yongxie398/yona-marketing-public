#!/usr/bin/env python3
"""
Debug script to check environment variable loading
"""

import os
from pathlib import Path

def debug_environment():
    """Debug environment variable loading"""
    print("=" * 60)
    print("Environment Debug")
    print("=" * 60)
    
    # Check current working directory
    print(f"Current working directory: {os.getcwd()}")
    
    # Check if .env file exists
    env_path = Path(__file__).parent / ".env"
    print(f".env file path: {env_path}")
    print(f".env file exists: {env_path.exists()}")
    
    # Read .env file directly
    if env_path.exists():
        print("\n.env file contents:")
        with open(env_path, 'r') as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    if 'AWS_ACCESS_KEY_ID' in line:
                        key, value = line.strip().split('=', 1)
                        print(f"{key}: {'SET' if value and value != 'your_aws_access_key_id_here' else 'NOT SET/PLACEHOLDER'}")
                    elif 'AWS_SECRET_ACCESS_KEY' in line:
                        key, value = line.strip().split('=', 1)
                        print(f"{key}: {'SET' if value and value != 'your_aws_secret_access_key_here' else 'NOT SET/PLACEHOLDER'}")
                    elif 'AWS_REGION' in line or 'EMAIL_PROVIDER' in line:
                        print(line.strip())
    
    # Check environment variables
    print("\nEnvironment variables:")
    aws_vars = ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_REGION', 'EMAIL_PROVIDER']
    for var in aws_vars:
        value = os.getenv(var)
        if value:
            print(f"{var}: {value[:10]}..." if len(value) > 10 else f"{var}: {value}")
        else:
            print(f"{var}: NOT SET")
    
    # Try loading with python-dotenv
    try:
        from dotenv import load_dotenv
        print("\nTrying to load .env with python-dotenv...")
        load_dotenv(env_path)
        
        print("After dotenv.load_dotenv():")
        for var in aws_vars:
            value = os.getenv(var)
            if value:
                print(f"{var}: {value[:10]}..." if len(value) > 10 else f"{var}: {value}")
            else:
                print(f"{var}: NOT SET")
    except ImportError:
        print("python-dotenv not available")

if __name__ == "__main__":
    debug_environment()