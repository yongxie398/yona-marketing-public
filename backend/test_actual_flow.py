#!/usr/bin/env python3
"""
Test script to simulate actual email sending flow with real store data.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID
from datetime import datetime, timezone

async def test_actual_flow():
    from app.services.database_service import db_service
    from app.services.context_assembler import ContextAssembler
    from app.services.message_builders import (
        BrowseAbandonmentVariableBuilder, 
        MessageBuilderContext, 
        AIContentGenerator,
        VariableBuilderFactory
    )
    from app.services.enhanced_ai_agent import enhanced_ai_agent_service
    
    # Test store ID from the user's query
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print("=" * 60)
    print("TESTING ACTUAL EMAIL GENERATION FLOW")
    print("=" * 60)
    
    # Step 1: Get store directly from DB
    print("\n1. Getting store from database...")
    store = await db_service.get_store(store_id)
    print(f"   Store ID: {store.id}")
    print(f"   Store brand_tone: {store.brand_tone}")
    print(f"   Store name: {store.name}")
    
    # Step 2: Build store context (as done in context_assembler)
    print("\n2. Building store context via ContextAssembler...")
    assembler = ContextAssembler(db_service)
    store_context = await assembler._build_store_context(store_id)
    print(f"   Store context brand_tone: {store_context.get('brand_tone')}")
    
    # Step 3: Simulate full context as would be built in production
    print("\n3. Building full context...")
    full_context = {
        "customer": {
            "first_name": "Steven", 
            "id": "test-customer-id", 
            "email": "steven@example.com"
        },
        "store": store_context,
        "product": {
            "title": "The Collection Snowboard: Hydrogen", 
            "price": "600.00", 
            "handle": "snowboard-hydrogen"
        },
        "trigger_event": {
            "payload": {
                "customer": {"first_name": "Steven", "email": "steven@example.com"},
                "line_items": [{"title": "The Collection Snowboard: Hydrogen", "price": "600.00", "quantity": 1}],
                "total_price": "600.00",
                "currency": "USD"
            }
        },
        "cart": {
            "line_items": [
                {"title": "The Collection Snowboard: Hydrogen", "price": "600.00", "quantity": 1}
            ], 
            "total_price": 600.00, 
            "currency": "USD"
        },
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    # Step 4: Build variables using the factory (as done in _generate_message_content)
    print("\n4. Building variables via VariableBuilderFactory...")
    campaign_type = "browse_abandonment"
    builder = VariableBuilderFactory.get_builder(campaign_type)
    builder_context = MessageBuilderContext(
        context=full_context,
        service=enhanced_ai_agent_service,
        campaign_type=campaign_type
    )
    variables = await builder.build(builder_context)
    
    print(f"   Variables brand_tone: {variables.get('brand_tone')}")
    print(f"   Variables greeting_line: {variables.get('greeting_line')}")
    print(f"   Variables first_name: {variables.get('first_name')}")
    print(f"   Variables store_name: {variables.get('store_name')}")
    
    # Step 5: Generate content using AIContentGenerator (fallback path)
    print("\n5. Generating content via AIContentGenerator (fallback)...")
    ai_generator = AIContentGenerator(ai_client=None)
    content_result = await ai_generator.generate(
        campaign_type=campaign_type,
        variables=variables,
        store=store_context,
        template_id=2  # browse_abandonment
    )
    
    print(f"   Content result success: {content_result.get('success')}")
    email = content_result.get('email', {})
    print(f"   Generated subject: {email.get('subject', 'N/A')}")
    print(f"   Generated body (first 500 chars):\n{email.get('body', 'N/A')[:500]}...")
    
    # Check if the greeting matches the expected professional tone
    body = email.get('body', '')
    if "we saved these for you" in body.lower():
        print("\n   ✓ CORRECT: Using 'professional' tone greeting")
    elif "your items are waiting" in body.lower():
        print("\n   ✗ BUG: Using 'friendly' tone greeting instead of 'professional'")
    else:
        print(f"\n   ? UNKNOWN: Could not identify greeting tone in body")

if __name__ == "__main__":
    asyncio.run(test_actual_flow())
