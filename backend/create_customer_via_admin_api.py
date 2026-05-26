#!/usr/bin/env python3
"""
Script to create a customer via Shopify Admin API to trigger the customer creation event
"""

import requests
import json
import uuid
from datetime import datetime
import time

def create_customer_via_admin_api():
    """Create a customer via Shopify Admin API to trigger the customer creation event"""
    
    # Get store information to access the access token
    store_url = "http://127.0.0.1:8000/api/v1/stores/domain/yona-test-store.myshopify.com"
    
    print("Getting store information to access the access token...")
    try:
        store_response = requests.get(store_url, timeout=30)
        if store_response.status_code != 200:
            print(f"❌ Failed to get store: {store_response.status_code}")
            print(f"Response: {store_response.text}")
            return False
        
        store_data = store_response.json()
        store_id = str(store_data['id'])
        access_token = store_data.get('access_token')
        domain = store_data.get('domain')
        
        print(f"Found store ID: {store_id}")
        print(f"Store domain: {domain}")
        
        if not access_token:
            print("❌ Access token not found in store data")
            print("You'll need to manually provide the access token or configure it properly")
            return False
        
        # Create customer via Shopify Admin API
        shopify_url = f"https://{domain.replace('.myshopify.com', '')}.myshopify.com/admin/api/2024-10/customers.json"
        
        # Prepare customer data with a unique email
        unique_email = f"test_{int(time.time())}@example.com"
        
        customer_data = {
            "customer": {
                "first_name": "Test",
                "last_name": "Customer", 
                "email": unique_email,
                "verified_email": True,
                "accepts_marketing": True
            }
        }
        
        headers = {
            "Content-Type": "application/json",
            "X-Shopify-Access-Token": access_token,
            "Accept": "application/json"
        }
        
        print(f"Creating customer via Shopify Admin API...")
        print(f"URL: {shopify_url}")
        print(f"Customer data: {json.dumps(customer_data, indent=2)}")
        
        response = requests.post(shopify_url, json=customer_data, headers=headers, timeout=30)
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        
        if response.status_code == 201:
            customer_response = response.json()
            customer_id = customer_response.get('customer', {}).get('id')
            print(f"✅ Customer created successfully! Customer ID: {customer_id}")
            print("This should have triggered the customers/create webhook which will be processed by the backend.")
            return True
        else:
            print("❌ Failed to create customer via Shopify Admin API")
            return False
            
    except Exception as e:
        print(f"❌ Error creating customer via Shopify Admin API: {str(e)}")
        return False

if __name__ == "__main__":
    create_customer_via_admin_api()