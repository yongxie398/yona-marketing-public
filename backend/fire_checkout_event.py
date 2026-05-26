#!/usr/bin/env python3
"""
Script to fire a checkout creation event directly to the backend events endpoint
"""

import requests
import json
import uuid
from datetime import datetime

def fire_checkout_event():
    """Fire a checkout creation event directly to the backend"""
    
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
        
        # Create the checkout event payload
        event_payload = {
            "event_type": "checkout_started",  # Internal event type for checkout creation
            "source": "shopify",
            "timestamp": datetime.utcnow().isoformat(),
            "occurred_at": datetime.utcnow().isoformat(),  # Adding the required field
            "store_id": store_id,
            "customer_id": customer_id,
            "payload": {
                "id": str(uuid.uuid4()),  # Simulated checkout ID
                "token": str(uuid.uuid4()),
                "cart_token": str(uuid.uuid4()),
                "email": "271162565@qq.com",
                "note": "",
                "referring_site": "https://yona-test-store.myshopify.com",
                "landing_site": "/",
                "created_at": datetime.utcnow().isoformat(),
                "updated_at": datetime.utcnow().isoformat(),
                "taxes_included": False,
                "total_weight": 0,
                "currency": "USD",
                "completed_at": None,
                "closed_at": None,
                "user_id": None,
                "location_id": None,
                "source_identifier": None,
                "source_url": None,
                "device_id": None,
                "phone": "",
                "customer_locale": "en",
                "line_items": [
                    {
                        "id": str(uuid.uuid4()),
                        "variant_id": "47202590753025",  # Using the gift card variant ID we found
                        "title": "Gift Card",
                        "quantity": 1,
                        "price": "10.00",
                        "grams": 0,
                        "sku": "",
                        "vendor": "yona-test-store",
                        "gift_card": True,
                        "taxable": False,
                        "requires_shipping": False,
                        "fulfillable_quantity": 0,
                        "total_discount": "0.00",
                        "fulfillment_status": None,
                        "tax_lines": []
                    }
                ],
                "shipping_address": {
                    "first_name": "Test",
                    "last_name": "Customer",
                    "company": None,
                    "address1": "",
                    "address2": "",
                    "city": "",
                    "province": "",
                    "country": "United States",
                    "zip": "",
                    "phone": "",
                    "name": "Test Customer",
                    "province_code": None,
                    "country_code": "US",
                    "latitude": None,
                    "longitude": None
                },
                "tax_lines": [],
                "payment_gateway_names": [],
                "total_tax": "0.00",
                "subtotal_price": "10.00",
                "total_discounts": "0.00",
                "total_line_items_price": "10.00",
                "total_price": "10.00",
                "total_duties": None
            }
        }
        
        # Send the event to the backend
        events_url = "http://127.0.0.1:8000/api/v1/events"
        headers = {
            "Content-Type": "application/json"
        }
        
        print(f"Firing checkout_started event to backend...")
        print(f"Event payload: {json.dumps(event_payload, indent=2)}")
        
        response = requests.post(events_url, json=event_payload, headers=headers, timeout=30)
        
        print(f"Response status: {response.status_code}")
        print(f"Response body: {response.text}")
        
        if response.status_code in [200, 201]:
            print("✅ Checkout event fired successfully!")
            print("The backend should process this event and potentially trigger AI decisions.")
            return True
        else:
            print("❌ Failed to fire checkout event")
            return False
            
    except Exception as e:
        print(f"❌ Error firing checkout event: {str(e)}")
        return False

if __name__ == "__main__":
    fire_checkout_event()