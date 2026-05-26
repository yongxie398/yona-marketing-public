#!/usr/bin/env python3
"""
Test script to fire a customer creation event to the backend
"""

import requests
import json
import uuid
from datetime import datetime

def fire_customer_creation_event():
    """Fire a customer creation event to the backend"""
    
    # First, get the store to find its ID
    store_url = "http://localhost:8000/api/v1/stores/domain/yona-test-store.myshopify.com"
    
    print("Getting store information...")
    try:
        store_response = requests.get(store_url)
        if store_response.status_code != 200:
            print(f"❌ Failed to get store: {store_response.status_code}")
            print(f"Response: {store_response.text}")
            return False
            
        store_data = store_response.json()
        store_id = str(store_data['id'])
        print(f"Found store ID: {store_id}")
        
        # Define the event data in the correct format to simulate the customers/create webhook
        event_data = {
            "store_id": store_id,  # Use the actual store ID
            "external_customer_id": str(uuid.uuid4()),  # External customer ID from Shopify
            "event_type": "customer_created",  # Use the mapped internal event type
            "occurred_at": datetime.utcnow().isoformat(),  # Proper datetime format
            "payload": {
                "id": str(uuid.uuid4()),
                "email": "271162565@qq.com",
                "first_name": "Test",
                "last_name": "Customer",
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "verified_email": True,
                "accepts_marketing": True,
                "currency": "USD",
                "customer": {
                    "id": str(uuid.uuid4()),
                    "email": "271162565@qq.com",
                    "first_name": "Test",
                    "last_name": "Customer",
                    "accepts_marketing": True
                }
            }
        }
        
        # Alternative: Fire the event using the dynamic router path (which mimics webhook processing)
        # This is the path that EnhancedEventRouter takes
        webhook_style_event = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.utcnow().isoformat(),
            "verb": "customers/create",  # Raw Shopify webhook event type
            "payload": {
                "id": 9097492267265,  # Simulating a real Shopify customer ID
                "email": "271162565@qq.com",
                "first_name": "Test",
                "last_name": "Customer",
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "verified_email": True,
                "accepts_marketing": True,
                "currency": "USD",
                "customer": {
                    "id": 9097492267265,
                    "email": "271162565@qq.com",
                    "first_name": "Test",
                    "last_name": "Customer",
                    "accepts_marketing": True
                }
            }
        }
        
        # Use the webhook-style event which will be processed by EnhancedEventRouter
        event_data = webhook_style_event
        
        # Send the event to the correct endpoint
        url = "http://localhost:8000/api/v1/events/"  # Note the trailing slash
        
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        print("Firing customer creation event...")
        print(f"Event data: {json.dumps(event_data, indent=2)}")
        
        response = requests.post(url, json=event_data, headers=headers)
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        
        if response.status_code == 200:
            print("✅ Customer creation event fired successfully!")
            return True
        else:
            print("❌ Failed to fire customer creation event")
            return False
            
    except Exception as e:
        print(f"❌ Error firing event: {str(e)}")
        return False

if __name__ == "__main__":
    fire_customer_creation_event()