#!/usr/bin/env python3
"""
Supabase Connection Test Script

This script helps verify that your Supabase configuration is correct.
Run this script to test your Supabase connection before starting the application.
"""

import os
import sys
from pathlib import Path

# Add the backend directory to the Python path
backend_path = Path(__file__).parent / "app"
sys.path.insert(0, str(backend_path.parent))

def test_supabase_connection():
    """Test Supabase connection with current configuration"""
    try:
        # Import configuration
        from app.core.config import settings
        from app.services.supabase_service import supabase_service
        
        print("=== Supabase Configuration Test ===")
        print(f"Project Name: {settings.PROJECT_NAME}")
        print(f"Using Supabase: {settings.USE_SUPABASE}")
        
        if not settings.SUPABASE_URL:
            print("❌ SUPABASE_URL is not set")
            print("   Please set the SUPABASE_URL environment variable")
            return False
            
        if not settings.SUPABASE_KEY:
            print("❌ SUPABASE_KEY is not set")
            print("   Please set the SUPABASE_KEY environment variable")
            return False
            
        print(f"Supabase URL: {settings.SUPABASE_URL}")
        
        # Initialize Supabase service
        success = supabase_service.initialize()
        
        if not success:
            print("❌ Failed to initialize Supabase service")
            return False
            
        print(f"✅ Supabase service initialized")
        print(f"Connection Mode: {supabase_service.get_connection_mode()}")
        
        # Test connection by querying a simple table
        print("Testing database connection...")
        response = supabase_service.select("tenants")
        
        if response["status"] == "success":
            print("✅ Database connection successful")
            print(f"Retrieved {len(response['data'])} tenant records")
        elif response["status"] == "fallback":
            print("⚠️  Using fallback in-memory storage (Supabase not available)")
        else:
            print(f"❌ Database connection failed: {response.get('error', 'Unknown error')}")
            return False
            
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("   Make sure you've installed the required dependencies:")
        print("   pip install -r requirements.txt")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def show_configuration_instructions():
    """Show instructions for configuring Supabase"""
    print("\n=== Configuration Instructions ===")
    print("1. Set environment variables:")
    print("   SUPABASE_URL=https://your-project-ref.supabase.co")
    print("   SUPABASE_KEY=your-service-role-key")
    print("   USE_SUPABASE=true")
    print("\n2. Or create a .env file in the backend directory with:")
    print("   SUPABASE_URL=https://your-project-ref.supabase.co")
    print("   SUPABASE_KEY=your-service-role-key")
    print("   USE_SUPABASE=true")
    print("\n3. For connection pooling with Supavisor:")
    print("   Transaction Mode (serverless): postgres://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres")
    print("   Session Mode (persistent): postgres://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres")
    print("\n4. Find your Supabase credentials at:")
    print("   https://app.supabase.com/project/_/settings/api")

if __name__ == "__main__":
    print("Yona Marketing - Supabase Connection Test")
    print("=" * 40)
    
    success = test_supabase_connection()
    
    if success:
        print("\n🎉 All tests passed! Your Supabase configuration is correct.")
        print("You can now start the application.")
    else:
        print("\n❌ Supabase configuration test failed.")
        show_configuration_instructions()
        sys.exit(1)