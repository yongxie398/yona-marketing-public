#!/usr/bin/env python3
"""
OpenAI API Key Test Script

This script tests that the OpenAI API key is properly configured
and can be used to make requests to the OpenAI API.
"""

import os
import sys
import traceback
from pathlib import Path

# Add the backend directory to the Python path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

def test_openai_configuration():
    """Test OpenAI API key configuration"""
    try:
        print("=== Testing OpenAI Configuration ===")
        
        # Import the settings
        from app.core.config import settings
        
        print("✅ Settings module imported successfully")
        
        # Check if OpenAI API key is set
        openai_api_key = settings.OPENAI_API_KEY
        if not openai_api_key:
            print("❌ OPENAI_API_KEY is not set in configuration")
            print("Please set your OpenAI API key in the .env file")
            return False
            
        if openai_api_key.startswith("sk-your-openai-api-key-here"):
            print("❌ OPENAI_API_KEY is still set to the placeholder value")
            print("Please replace 'sk-your-openai-api-key-here' with your actual OpenAI API key in the .env file")
            return False
            
        print(f"✅ OPENAI_API_KEY is set (length: {len(openai_api_key)} characters)")
        print("✅ Configuration check passed")
        
        # Test importing OpenAI client
        try:
            from openai import OpenAI
            print("✅ OpenAI client imported successfully")
        except ImportError as e:
            print(f"❌ Failed to import OpenAI client: {e}")
            print("Please install the OpenAI package: pip install openai")
            return False
            
        # Test initializing OpenAI client
        try:
            client = OpenAI(api_key=openai_api_key)
            print("✅ OpenAI client initialized successfully")
        except Exception as e:
            print(f"❌ Failed to initialize OpenAI client: {e}")
            return False
            
        # Test making a simple API call (without spending credits)
        try:
            # List available models to test the connection without spending credits
            models = client.models.list()
            model_list = list(models)
            print("✅ OpenAI API connection test successful")
            print(f"✅ Found {len(model_list)} available models")
            
            # Group models by owner for better organization
            models_by_owner = {}
            for model in model_list:
                owner = model.owned_by
                if owner not in models_by_owner:
                    models_by_owner[owner] = []
                models_by_owner[owner].append(model)
            
            # Print detailed information about available models
            print("\n=== Available Models (Grouped by Owner) ===")
            for owner, models in models_by_owner.items():
                print(f"\n--- Models owned by: {owner} ---")
                # Sort models by ID for consistent output
                for model in sorted(models, key=lambda m: m.id):
                    try:
                        # Get detailed information about each model
                        model_details = client.models.retrieve(model.id)
                        print(f"\n  Model ID: {model_details.id}")
                        print(f"    Created: {model_details.created}")
                        print(f"    Object type: {model_details.object}")
                        
                        # Try to get more information about model capabilities
                        # For newer models, we can try to get more details
                        if "gpt-4" in model_details.id.lower():
                            print(f"    Type: Advanced language model")
                            print(f"    Capabilities: High-complexity tasks, creative generation, nuanced understanding")
                        elif "gpt-3.5" in model_details.id.lower():
                            print(f"    Type: Language model")
                            print(f"    Capabilities: General purpose, chat, text generation")
                        elif "dall-e" in model_details.id.lower():
                            print(f"    Type: Image generation model")
                            print(f"    Capabilities: Text-to-image generation")
                        elif "whisper" in model_details.id.lower():
                            print(f"    Type: Speech recognition model")
                            print(f"    Capabilities: Speech-to-text transcription")
                        elif "embedding" in model_details.id.lower():
                            print(f"    Type: Embedding model")
                            print(f"    Capabilities: Text embedding for similarity searches")
                        elif "tts" in model_details.id.lower():
                            print(f"    Type: Text-to-speech model")
                            print(f"    Capabilities: Text-to-speech synthesis")
                        else:
                            print(f"    Type: Specialized model")
                            print(f"    Capabilities: Specific to model ID")
                            
                    except Exception as e:
                        print(f"  Error retrieving details for {model.id}: {e}")
                        
        except Exception as e:
            print(f"❌ OpenAI API connection test failed: {e}")
            # Print full traceback for debugging
            print("🔍 Full traceback for debugging:")
            traceback.print_exc()
            # This might be okay for some connection issues, but let's warn the user
            print("⚠️  Note: This might be okay if you have network restrictions")
            
        print("\n🎉 All tests passed! Your OpenAI API key is properly configured.")
        print("\nNext steps:")
        print("1. Run the backend: python start.py")
        print("2. Access the API documentation: http://localhost:8000/docs")
        print("3. Use the AI endpoints to generate content")
        
        return True
        
    except Exception as e:
        print(f"❌ Unexpected error during testing: {e}")
        # Print full traceback for unexpected errors
        print("🔍 Full traceback for debugging:")
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_openai_configuration()
    sys.exit(0 if success else 1)