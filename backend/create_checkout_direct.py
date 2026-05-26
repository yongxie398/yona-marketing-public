#!/usr/bin/env python3
"""
Script to create a checkout via Shopify Admin API with the exact format requested
"""

import requests
import json
import uuid
from datetime import datetime

def get_access_token():
    """Get the access token from the store"""
    store_url = "http://127.0.0.1:8000/api/v1/stores/domain/yona-test-store.myshopify.com"
    
    print("Getting store information to access the access token...")
    try:
        store_response = requests.get(store_url, timeout=30)
        if store_response.status_code != 200:
            print(f"❌ Failed to get store: {store_response.status_code}")
            print(f"Response: {store_response.text}")
            return None, None, None
        
        store_data = store_response.json()
        store_id = str(store_data['id'])
        access_token = store_data.get('access_token')
        domain = store_data.get('domain')
        
        print(f"Found store ID: {store_id}")
        print(f"Store domain: {domain}")
        
        if not access_token:
            print("❌ Access token not found in store data")
            return None, None, None
        
        return access_token, domain, store_id
        
    except Exception as e:
        print(f"❌ Error getting store information: {str(e)}")
        return None, None, None

def get_product_variant_id(access_token, domain):
    """Get a product variant ID from the store to use in the checkout"""
    print("Getting a product variant ID from the store...")
    
    url = f"https://{domain.replace('.myshopify.com', '')}.myshopify.com/admin/api/2024-10/products.json"
    
    headers = {
        "Content-Type": "application/json",
        "X-Shopify-Access-Token": access_token,
        "Accept": "application/json"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code != 200:
            print(f"❌ Failed to get products: {response.status_code}")
            print(f"Response: {response.text}")
            return None
        
        products_data = response.json()
        products = products_data.get('products', [])
        
        if not products:
            print("❌ No products found in the store")
            return None
        
        # Get the first product's first variant
        first_product = products[0]
        variants = first_product.get('variants', [])
        
        if not variants:
            print("❌ No variants found in the first product")
            return None
        
        variant_id = variants[0]['id']
        print(f"✅ Found variant ID: {variant_id} from product: {first_product['title']}")
        return variant_id
        
    except Exception as e:
        print(f"❌ Error getting product variant ID: {str(e)}")
        return None

def create_checkout_via_admin_api():
    """Create a checkout via Shopify Admin API with the exact format requested"""
    
    access_token, domain, store_id = get_access_token()
    if not access_token:
        print("❌ Cannot proceed without access token")
        return False
    
    # Get a product variant ID to use in the checkout
    variant_id = get_product_variant_id(access_token, domain)
    if not variant_id:
        print("❌ Could not get a product variant ID")
        return False
    
    # Create checkout via Shopify Admin API using the exact format requested
    shopify_url = f"https://{domain.replace('.myshopify.com', '')}.myshopify.com/admin/api/2024-10/checkouts.json"
    
    checkout_data = {
        "checkout": {
            "line_items": [
                {
                    "variant_id": variant_id,
                    "quantity": 1
                }
            ],
            "email": "271162565@qq.com"  # Using the email from project configuration
        }
    }
    
    headers = {
        "Content-Type": "application/json",
        "X-Shopify-Access-Token": access_token,
        "Accept": "application/json"
    }
    
    print(f"Creating checkout via Shopify Admin API...")
    print(f"URL: {shopify_url}")
    print(f"Checkout data: {json.dumps(checkout_data, indent=2)}")
    
    response = requests.post(shopify_url, json=checkout_data, headers=headers, timeout=30)
    
    print(f"Response status: {response.status_code}")
    print(f"Response body: {response.text}")
    
    if response.status_code in [200, 201, 202]:
        checkout_response = response.json()
        checkout_id = checkout_response.get('checkout', {}).get('id')
        print(f"✅ Checkout created successfully! Checkout ID: {checkout_id}")
        print("This should have triggered the checkouts/create webhook which will be processed by the backend.")
        return True
    else:
        print("❌ Failed to create checkout via Shopify Admin API")
        return False

if __name__ == "__main__":
    create_checkout_via_admin_api()