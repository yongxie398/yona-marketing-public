#!/usr/bin/env python3
"""
Test script to verify that customer update events properly update marketing consent
"""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock
from app.services.event_processor import EventProcessor
from app.models.customer import CustomerCreate


async def test_customer_update_marketing_consent():
    """Test that customer update events properly handle marketing consent changes"""
    
    # Create a mock database service
    mock_db = MagicMock()
    mock_db.create_customer = AsyncMock()
    mock_db.update_customer = AsyncMock()
    mock_db.get_customer = AsyncMock()
    
    # Create a customer to return for lookups
    mock_customer = MagicMock()
    mock_customer.id = uuid.uuid4()
    mock_customer.marketing_opt_in = False
    
    # Configure the mock to return the customer for lookups
    mock_db._get_internal_customer_by_external_id = AsyncMock(return_value=mock_customer)
    
    # Create the event processor
    processor = EventProcessor(mock_db)
    
    # Test event data simulating a customer update with marketing consent
    event_data = {
        "id": "test_event_123",
        "customer": {
            "id": "123456789"
        },
        "verb": "customers/update",
        "timestamp": "2023-01-01T10:00:00Z",
        "payload": {
            "customer": {
                "id": "123456789",
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "User",
                "email_marketing_consent": {
                    "state": "subscribed"
                },
                "accepts_marketing": True
            }
        }
    }
    
    store_id = str(uuid.uuid4())
    
    print("Testing customer update with marketing consent...")
    print(f"Event data: {event_data}")
    
    # Process the event
    result = await processor.process_event(event_data, store_id)
    
    print(f"Event processing result: {result}")
    
    # Verify that update_customer was called with the correct marketing_opt_in value
    assert mock_db.update_customer.called, "update_customer should have been called"
    
    # Get the call arguments
    call_args = mock_db.update_customer.call_args
    customer_id_arg, customer_update_arg = call_args[0]
    
    # Verify the marketing_opt_in was set to True
    assert customer_update_arg.marketing_opt_in is True, f"Expected marketing_opt_in to be True, got {customer_update_arg.marketing_opt_in}"
    
    print("✅ Test passed! Customer update with marketing consent works correctly.")


async def test_customer_update_unsubscribe():
    """Test that customer update events properly handle unsubscribe"""
    
    # Create a mock database service
    mock_db = MagicMock()
    mock_db.create_customer = AsyncMock()
    mock_db.update_customer = AsyncMock()
    mock_db.get_customer = AsyncMock()
    
    # Create a customer to return for lookups
    mock_customer = MagicMock()
    mock_customer.id = uuid.uuid4()
    mock_customer.marketing_opt_in = True
    
    # Configure the mock to return the customer for lookups
    mock_db._get_internal_customer_by_external_id = AsyncMock(return_value=mock_customer)
    
    # Create the event processor
    processor = EventProcessor(mock_db)
    
    # Test event data simulating a customer update with unsubscribed marketing consent
    event_data = {
        "id": "test_event_124",
        "customer": {
            "id": "123456789"
        },
        "verb": "customers/update",
        "timestamp": "2023-01-01T10:00:00Z",
        "payload": {
            "customer": {
                "id": "123456789",
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "User",
                "email_marketing_consent": {
                    "state": "unsubscribed"
                },
                "accepts_marketing": False
            }
        }
    }
    
    store_id = str(uuid.uuid4())
    
    print("\nTesting customer update with marketing unsubscription...")
    print(f"Event data: {event_data}")
    
    # Process the event
    result = await processor.process_event(event_data, store_id)
    
    print(f"Event processing result: {result}")
    
    # Verify that update_customer was called with the correct marketing_opt_in value
    assert mock_db.update_customer.called, "update_customer should have been called"
    
    # Get the call arguments
    call_args = mock_db.update_customer.call_args
    customer_id_arg, customer_update_arg = call_args[0]
    
    # Verify the marketing_opt_in was set to False
    assert customer_update_arg.marketing_opt_in is False, f"Expected marketing_opt_in to be False, got {customer_update_arg.marketing_opt_in}"
    
    print("✅ Test passed! Customer update with unsubscription works correctly.")


if __name__ == "__main__":
    print("Running customer update tests...")
    asyncio.run(test_customer_update_marketing_consent())
    asyncio.run(test_customer_update_unsubscribe())
    print("\n🎉 All tests passed!")