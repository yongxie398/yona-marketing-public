#!/usr/bin/env python3
"""
Ollama Model Check Script

This script checks if Ollama is installed locally and provides information
about available models that can be downloaded and used, including cloud options.
"""

import os
import sys
import subprocess
import traceback
from pathlib import Path

# Add the backend directory to the Python path
backend_path = Path(__file__).parent
sys.path.insert(0, str(backend_path))

def check_ollama_installation():
    """Check if Ollama is installed and available"""
    try:
        # Check if Ollama is installed by trying to get its version
        result = subprocess.run(['ollama', '--version'], 
                              capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print("✅ Ollama is installed")
            print(f"Version: {result.stdout.strip()}")
            return True
        else:
            print("❌ Ollama is not installed or not in PATH")
            return False
    except FileNotFoundError:
        print("❌ Ollama is not installed or not in PATH")
        return False
    except Exception as e:
        print(f"❌ Error checking Ollama installation: {e}")
        return False

def list_available_ollama_models():
    """List popular Ollama models that can be downloaded"""
    print("\n=== Popular Ollama Models ===")
    models = [
        {
            "name": "llama3.1",
            "description": "Latest Llama 3.1 model from Meta",
            "capabilities": "General purpose, chat, reasoning",
            "size": "8B parameters",
            "command": "ollama pull llama3.1"
        },
        {
            "name": "llama3",
            "description": "Llama 3 model from Meta",
            "capabilities": "General purpose, chat, coding",
            "size": "8B parameters",
            "command": "ollama pull llama3"
        },
        {
            "name": "mistral",
            "description": "Mistral 7B model",
            "capabilities": "Chat, text completion",
            "size": "7B parameters",
            "command": "ollama pull mistral"
        },
        {
            "name": "mixtral",
            "description": "Mixtral 8x7B model",
            "capabilities": "Advanced reasoning, multilingual",
            "size": "46.7B parameters",
            "command": "ollama pull mixtral"
        },
        {
            "name": "phi3",
            "description": "Phi-3 model from Microsoft",
            "capabilities": "Compact but powerful, coding",
            "size": "3.8B parameters",
            "command": "ollama pull phi3"
        },
        {
            "name": "gemma2",
            "description": "Gemma 2 model from Google",
            "capabilities": "Efficient, good performance",
            "size": "9B parameters",
            "command": "ollama pull gemma2"
        },
        {
            "name": "qwen2",
            "description": "Qwen 2 model from Tongyi Lab",
            "capabilities": "Multilingual, coding, reasoning",
            "size": "7B parameters",
            "command": "ollama pull qwen2"
        }
    ]
    
    for model in models:
        print(f"\n--- {model['name']} ---")
        print(f"  Description: {model['description']}")
        print(f"  Capabilities: {model['capabilities']}")
        print(f"  Size: {model['size']}")
        print(f"  Install command: {model['command']}")

def check_local_ollama_models():
    """Check what Ollama models are already installed locally"""
    try:
        print("\n=== Checking Locally Installed Ollama Models ===")
        result = subprocess.run(['ollama', 'list'], 
                              capture_output=True, text=True, timeout=15)
        if result.returncode == 0:
            if result.stdout.strip():
                print("Locally installed models:")
                print(result.stdout)
            else:
                print("No models currently installed locally")
        else:
            print("Failed to retrieve local model list")
            print(f"Error: {result.stderr}")
    except Exception as e:
        print(f"Error checking local Ollama models: {e}")

def provide_installation_instructions():
    """Provide instructions for installing Ollama"""
    print("\n=== Ollama Installation Instructions ===")
    print("To install Ollama locally:")
    print("\nWindows:")
    print("1. Download the Windows installer from https://ollama.com/download/OllamaSetup.exe")
    print("2. Run the installer and follow the setup wizard")
    print("3. Restart your terminal/command prompt")
    print("\nmacOS:")
    print("1. Download the macOS installer from https://ollama.com/download/Ollama-darwin.zip")
    print("2. Extract and run the installer")
    print("\nLinux:")
    print("1. Run the following command:")
    print("   curl -fsSL https://ollama.com/install.sh | sh")
    print("\nAfter installation, verify with: ollama --version")

def explain_ollama_cloud():
    """Explain Ollama Cloud options"""
    print("\n=== Ollama Cloud Options ===")
    print("Ollama Cloud allows you to use models without installing them locally:")
    print("\nBenefits of Ollama Cloud:")
    print("  • No need to download large model files")
    print("  • No local hardware requirements")
    print("  • Access to the latest models")
    print("  • Automatic updates")
    print("\nTo use Ollama Cloud:")
    print("  1. Sign up at https://ollama.com/cloud")
    print("  2. Get your API key")
    print("  3. Configure your application to use the cloud endpoint")
    print("  4. No local model installation required")
    print("\nNote: Ollama Cloud is a separate service from local Ollama installation.")
    print("You can use either local models OR cloud models, but not both simultaneously.")

def main():
    """Main function to check Ollama setup"""
    print("=== Ollama Setup Check ===")
    
    # Check if Ollama is installed
    is_installed = check_ollama_installation()
    
    if is_installed:
        # Check what models are locally installed
        check_local_ollama_models()
        
        # List available models that can be downloaded
        list_available_ollama_models()
        
        print("\n🎉 Ollama is ready to use!")
        print("To run a model: ollama run <model_name>")
        print("Example: ollama run llama3.1")
    else:
        # Provide installation instructions
        provide_installation_instructions()
        
        # Still list available models for reference
        list_available_ollama_models()
        
        print("\n💡 Once installed, you can download models with:")
        print("ollama pull <model_name>")
        print("Example: ollama pull llama3.1")
    
    # Explain Ollama Cloud options
    explain_ollama_cloud()

if __name__ == "__main__":
    main()