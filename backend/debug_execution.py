"""
Debug campaign execution
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

async def debug_execution():
    from app.services.enhanced_ai_agent import enhanced_ai_agent_service
    from app.services.message_builders import MessageBuilderContext, VariableBuilderFactory
    
    # Context from the test
    context = {
        "customer": {
            "id": "0c0aaf31-57ac-4e71-bca8-05820a31ec1c",
            "email": "yongxie398@gmail.com",
            "first_name": "Test",
            "last_name": "Customer"
        },
        "store": {
            "id": "c0bd2655-f86e-4441-bf59-a7080e72f3e5",
            "brand_tone": "professional",
            "name": "Yona Test Store",
            "domain": "yona-prod.myshopify.com"
        },
        "event_payload": {
            "line_items": [
                {"title": "Premium Yoga Mat", "price": "59.99", "quantity": 1},
                {"title": "Resistance Bands Set", "price": "24.99", "quantity": 2}
            ],
            "checkout_url": "https://yona-prod.myshopify.com/checkouts/test"
        }
    }
    
    # Build builder context
    builder_context = MessageBuilderContext(
        context=context,
        service=enhanced_ai_agent_service,
        campaign_type="checkout_abandonment"
    )
    
    # Get builder and build variables
    builder = VariableBuilderFactory.get_builder("checkout_abandonment")
    variables = await builder.build(builder_context)
    
    print("Variables built:")
    print(f"  store_name: {variables.get('store_name')}")
    print(f"  brand_tone: {variables.get('brand_tone')}")
    print(f"  first_name: {variables.get('first_name')}")
    
    # Test subject extraction
    subject = await enhanced_ai_agent_service._extract_email_subject(
        "test content", 
        "checkout_abandonment", 
        variables
    )
    print(f"\nExtracted subject: {subject}")

if __name__ == "__main__":
    asyncio.run(debug_execution())
