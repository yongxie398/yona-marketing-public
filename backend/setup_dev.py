#!/usr/bin/env python3
"""
Development Environment Setup Script

This script helps set up the development environment for Yona Marketing.
It will:
1. Check if Python 3.9+ is installed
2. Create a virtual environment
3. Install dependencies
4. Help configure environment variables
5. Initialize database tables and plan quotas
"""

import os
import sys
import subprocess
import venv
from pathlib import Path

def check_python_version():
    """Check if Python 3.9+ is installed"""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print(f"❌ Python 3.9+ required. Current version: {version.major}.{version.minor}")
        return False
    print(f"✅ Python {version.major}.{version.minor}.{version.micro} detected")
    return True

def create_virtual_environment():
    """Create a virtual environment"""
    venv_path = Path("venv")
    if venv_path.exists():
        print("⚠️  Virtual environment already exists")
        return True
        
    try:
        print("Creating virtual environment...")
        venv.create(venv_path, with_pip=True)
        print("✅ Virtual environment created")
        return True
    except Exception as e:
        print(f"❌ Failed to create virtual environment: {e}")
        return False

def install_dependencies():
    """Install Python dependencies"""
    try:
        # Determine the correct pip command based on OS
        if os.name == 'nt':  # Windows
            pip_cmd = ["venv\\Scripts\\pip", "install", "-r", "requirements.txt"]
        else:  # Unix/Linux/Mac
            pip_cmd = ["venv/bin/pip", "install", "-r", "requirements.txt"]
            
        print("Installing dependencies...")
        result = subprocess.run(pip_cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Dependencies installed successfully")
            return True
        else:
            print(f"❌ Failed to install dependencies: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Error installing dependencies: {e}")
        return False

def create_env_file():
    """Create a template .env file"""
    env_file = Path(".env")
    if env_file.exists():
        print("⚠️  .env file already exists")
        return True
        
    template = """# Database configuration (development)
DATABASE_URL=postgresql://user:password@localhost:5432/yona_marketing

# Supabase configuration (production)
SUPABASE_URL=
# SUPABASE_KEY accepts both legacy JWT service_role keys and new sb_secret_... service role keys
SUPABASE_KEY=
USE_SUPABASE=false

# AI Providers
OPENAI_API_KEY=  # Optional for development
DEV_LLM_PROVIDER=ollama
DEV_LLM_MODEL=llama3

# Security
SECRET_KEY=your-secret-key-here

# Multi-LLM Configuration
PROD_LLM_PROVIDER=openai
PROD_LLM_MODEL=gpt-4o
ANTHROPIC_API_KEY=
CLAUDE_MODEL=claude-3-haiku-20240307
DEFAULT_LLM_TIER=dev
"""
    
    try:
        env_file.write_text(template)
        print("✅ .env template created")
        print("📝 Please update the .env file with your actual configuration")
        return True
    except Exception as e:
        print(f"❌ Failed to create .env file: {e}")
        return False

def initialize_database():
    """Initialize database tables and plan quotas"""
    try:
        # Add the backend directory to Python path
        backend_path = Path(__file__).parent
        sys.path.insert(0, str(backend_path))
        
        # Import and run the plan quota initialization
        from init_plan_quotas import init_plan_quotas
        init_plan_quotas()
        
        print("✅ Database initialized successfully")
        return True
    except Exception as e:
        print(f"❌ Failed to initialize database: {e}")
        return False

def show_next_steps():
    """Show next steps after setup"""
    print("\n🎉 Development environment setup complete!")
    print("\nNext steps:")
    print("1. Update the .env file with your configuration")
    print("2. Activate the virtual environment:")
    if os.name == 'nt':  # Windows
        print("   venv\\Scripts\\activate")
    else:  # Unix/Linux/Mac
        print("   source venv/bin/activate")
    print("3. Run the application:")
    print("   uvicorn app.main:app --reload")
    print("4. Access the API at http://localhost:8000")
    print("5. View API documentation at http://localhost:8000/docs")

def main():
    """Main setup function"""
    print("Yona Marketing - Development Environment Setup")
    print("=" * 50)
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    # Change to backend directory if needed
    backend_dir = Path(__file__).parent
    if Path.cwd() != backend_dir:
        print(f"Changing to backend directory: {backend_dir}")
        os.chdir(backend_dir)
    
    # Create virtual environment
    if not create_virtual_environment():
        sys.exit(1)
    
    # Install dependencies
    if not install_dependencies():
        sys.exit(1)
    
    # Create .env file
    if not create_env_file():
        sys.exit(1)
    
    # Initialize database
    if not initialize_database():
        print("⚠️  Database initialization failed, but continuing...")
    
    # Show next steps
    show_next_steps()

if __name__ == "__main__":
    main()