#!/usr/bin/env python3
"""
AI Service Test Script

This script tests the AI service initialization and OpenAI integration.
"""

import os
import sys
from pathlib import Path

# Add the backend directory to the Python path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

def test_ai_service():
    """Test AI service initialization"""
    print("=== Testing AI Service ===")
    
    try:
        # Test importing the AI service
        from app.services.ai_service import AIService
        print("✅ AI Service module imported")
        
        # Test initializing the AI service
        ai_service = AIService()
        print("✅ AI Service initialized")
        
        # Check if OpenAI client was initialized
        if ai_service.openai_client:
            print("✅ OpenAI client is available")
        else:
            print("⚠️  OpenAI client is not available (this might be okay if you don't have Ollama running)")
            
        # Check if Ollama client was initialized
        if ai_service.ollama_client:
            print("✅ Ollama client is available")
        else:
            print("ℹ️  Ollama client is not available (Ollama not installed or not running)")
            
        print("\n🎉 AI Service test completed!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_ai_service()
    sys.exit(0 if success else 1)