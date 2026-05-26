"""Test script to call the backend API endpoint directly"""
import os
import sys
import requests

# Backend URL (from the debug logs)
BACKEND_URL = "https://shopify-dev-api.yonamark.com"
STORE_ID = "c0bd2655-f86e-4441-bf59-a7080e72f3e5"

def test_api_endpoint():
    """Test the API endpoint directly"""
    url = f"{BACKEND_URL}/api/v1/billing/stores/{STORE_ID}/pending-plan-change"

    print(f"Testing API endpoint: {url}")
    print("=" * 60)

    try:
        response = requests.get(url, timeout=10)
        print(f"Response status: {response.status_code}")
        print(f"Response headers: {dict(response.headers)}")
        print()

        if response.status_code == 200:
            data = response.json()
            print(f"Response body: {data}")

            if data.get("has_pending_change"):
                print("\n✅ has_pending_change is TRUE")
                print(f"Pending change: {data.get('pending_change')}")
            else:
                print("\n❌ has_pending_change is FALSE")
        else:
            print(f"❌ Error response: {response.text}")

    except Exception as e:
        print(f"❌ Exception: {e}")

if __name__ == "__main__":
    test_api_endpoint()
