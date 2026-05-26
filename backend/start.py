#!/usr/bin/env python3
"""
Yona Marketing - Startup Script

This script provides a simple way to start the Yona Marketing backend application.
It checks the configuration and starts the FastAPI application.
"""

import os
import sys
from pathlib import Path

# Add the app directory to the Python path
app_path = Path(__file__).parent / "app"
if str(app_path.parent) not in sys.path:
    sys.path.insert(0, str(app_path.parent))
import uvicorn

def check_configuration():
    """Check if the application is properly configured"""
    print("Checking configuration...")
    
    try:
        from app.core.config import settings
        
        # Check if SECRET_KEY is set
        if not settings.SECRET_KEY or settings.SECRET_KEY == "your-secret-key-here":
            print("⚠️  Warning: SECRET_KEY is not set or is using default value")
            print("   Please set a secure SECRET_KEY in your .env file")
        
        # Check database configuration
        if settings.USE_SUPABASE:
            if not settings.SUPABASE_URL:
                print("❌ Error: SUPABASE_URL is required when USE_SUPABASE=true")
                return False
            if not settings.SUPABASE_KEY:
                print("❌ Error: SUPABASE_KEY is required when USE_SUPABASE=true")
                return False
            print("✅ Supabase configuration detected")
        else:
            if not settings.DATABASE_URL or settings.DATABASE_URL == "postgresql://user:password@localhost:5432/yona_marketing":
                print("⚠️  Warning: DATABASE_URL is not set or is using default value")
                print("   Please set DATABASE_URL in your .env file")
            print("✅ Local database configuration detected")
        
        # Check AI configuration
        dev_provider = getattr(settings, 'DEV_LLM_PROVIDER', 'ollama')
        print(f"✅ AI configuration: {dev_provider} (development)")
        
        return True
        
    except Exception as e:
        print(f"❌ Configuration error: {e}")
        return False

def start_application():
    """Start the FastAPI application"""
    print("DEBUG: About to import uvicorn")
    print("Starting Yona Marketing backend...")
    
    try:
        import uvicorn
        print("DEBUG: uvicorn imported successfully")

        print("DEBUG: before importing app.main", flush=True)
        from app.main import app
        print("DEBUG: app imported successfully", flush=True)
        
        # Get port from environment or default to 8000
        port = int(os.getenv("PORT", 8000))
        
        print(f"🚀 Starting server on port {port}")
        print(f"📖 API Documentation: http://localhost:{port}/docs")
        print(f"📚 Redoc Documentation: http://localhost:{port}/redoc")
        
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=port,
            reload=False,
            log_level="info"
        )
        
    except ImportError as e:
        # Check if it's specifically uvicorn that's missing
        if "uvicorn" in str(e).lower():
            print("❌ Error: uvicorn not found. Please install dependencies:")
            print("   pip install -r requirements.txt")
        else:
            # Show the actual import error for debugging
            print(f"❌ Error: Failed to import required module: {e}")
            import traceback
            print("\nDetailed traceback:")
            traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error starting application: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

def main():
    """Main startup function"""
    print("Yona Marketing - AI Sales & Marketing Agent")
    print("=" * 45)
    
    # Check if we're in the right directory
    if not (Path("app") / "main.py").exists():
        print("❌ Error: app/main.py not found")
        print("   Please run this script from the backend directory")
        sys.exit(1)
    
    # Check configuration
    if not check_configuration():
        print("\n🔧 Please fix the configuration issues and try again")
        print("   See backend/README.md for setup instructions")
        sys.exit(1)
    
    print("\n✅ Configuration check passed")
    
    # Start the application
    start_application()

if __name__ == "__main__":
    main()