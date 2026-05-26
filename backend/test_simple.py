#!/usr/bin/env python3
"""Simple test to check API connectivity"""

import requests
import sys

BASE_URL = "https://shopify-dev-api.yonamark.com/api/v1"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

try:
    print("Testing API connectivity...")
    print(f"URL: {BASE_URL}/experiments/{STORE_ID}")
    
    # Test GET request (list experiments)
    response = requests.get(f"{BASE_URL}/experiments/{STORE_ID}", timeout=10)
    
    print(f"Status Code: {response.status_code}")
    
    if response.status_code == 200:
        data = response.json()
        print(f"Success! Found {len(data)} experiments")
        print("\nAPI is working correctly!")
    else:
        print(f"Error: {response.status_code}")
        print(f"Response: {response.text[:200]}")
        
except Exception as e:
    print(f"Exception occurred: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
