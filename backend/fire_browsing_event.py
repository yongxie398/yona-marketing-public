#!/usr/bin/env python3
"""
Script to fire a browsing event directly to the backend events endpoint
This should move the customer from 'unknown' to 'browsing' state
"""

import requests
import json
import uuid
from datetime import datetime

def fire_browsing_event():
    """Fire a browsing event directly to the backend"""
    
    # Get store information to get the store ID
    store_url = "http://127.0.0.1:8000/api/v1/stores/domain/yona-test-store.myshopify.com"
    
    print("Getting store information...")
    try:
        store_response = requests.get(store_url, timeout=30)
        if store_response.status_code != 200:
            print(f"❌ Failed to get store: {store_response.status_code}")
            print(f"Response: {store_response.text}")
            return False
        
        store_data = store_response.json()
        store_id = str(store_data['id'])
        print(f"Found store ID: {store_id}")
        
        # Use the customer ID that was just created in the database
        customer_id = "ad8af72c-cd15-4705-8432-8278cb1a871a"  # From the database query result
        print(f"Using customer ID: {customer_id}")
        
        # Create the browsing event payload
        event_payload = {
            "event_type": "page_viewed",  # Internal event type for browsing
            "source": "shopify",
            "timestamp": datetime.utcnow().isoformat(),
            "occurred_at": datetime.utcnow().isoformat(),  # Adding the required field
            "store_id": store_id,
            "customer_id": customer_id,
            "payload": {
                "id": str(uuid.uuid4()),  # Simulated page view ID
                "url": "https://yona-test-store.myshopify.com/products/test-product",
                "referrer": "https://google.com",
                "page_title": "Test Product Page",
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "customer_locale": "en",
                "currency": "USD",
                "user_agent": "Mozilla/5.0 (compatible; TestBot/1.0)",
                "ip_address": "127.0.0.1",
                "session_id": str(uuid.uuid4()),
                "properties": {
                    "product_id": "123456789",
                    "collection_id": "987654321",
                    "page_type": "product"
                }
            }
        }
        
        # Send the event to the backend
        events_url = "http://127.0.0.1:8000/api/v1/events"
        headers = {
            "Content-Type": "application/json"
        }
        
        print(f"Firing page_viewed event to backend...")
        print(f"Event payload: {json.dumps(event_payload, indent=2)}")
        
        response = requests.post(events_url, json=event_payload, headers=headers, timeout=30)
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        
        if response.status_code in [200, 201]:
            print("✅ Browsing event fired successfully!")
            print("The backend should process this event and potentially trigger AI decisions.")
            return True
        else:
            print("❌ Failed to fire browsing event")
            return False
            
    except Exception as e:
        print(f"❌ Error firing browsing event: {str(e)}")
        return False

if __name__ == "__main__":
    fire_browsing_event()