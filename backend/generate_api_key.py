#!/usr/bin/env python3
"""
Script to generate and display the AI Service API key
This script helps manage the API key used for authenticating external service requests
"""

import secrets
from app.core.config import settings

def generate_new_api_key():
    """Generate a new secure API key"""
    return secrets.token_urlsafe(32)

def main():
    print("=== AI Service API Key Management ===")
    print()
    print(f"Current API Key: {settings.AI_SERVICE_API_KEY}")
    print()
    print("To use this API key in your external service (like Shopify app):")
    print("1. Set this key in your service's configuration")
    print("2. Include it in the X-API-Key header for all requests to AI endpoints")
    print()
    print("Note: The API key is generated securely using secrets.token_urlsafe(32)")
    print("To regenerate, update the AI_SERVICE_API_KEY in app/core/config.py")

if __name__ == "__main__":
    main()
