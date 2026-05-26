#!/usr/bin/env python3
"""
Test script to verify brand_tone flows correctly through the entire pipeline.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID

async def test_brand_tone_full():
    from app.services.database_service import db_service
    from app.services.context_assembler import ContextAssembler
    from app.services.message_builders import BrowseAbandonmentVariableBuilder, MessageBuilderContext
    
    # Test store ID from the user's query
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    # Build store context
    assembler = ContextAssembler(db_service)
    store_context = await assembler._build_store_context(store_id)
    print(f"Store context brand_tone: {store_context.get('brand_tone')}")
    
    # Simulate the full context
    full_context = {
        "customer": {"first_name": "Steven", "id": "test-customer-id"},
        "store": store_context,
        "product": {"title": "Test Product", "price": "600.00"},
        "trigger_event": {"payload": {}}
    }
    
    # Test the variable builder
    builder = BrowseAbandonmentVariableBuilder()
    builder_context = MessageBuilderContext(
        context=full_context,
        service=None,
        campaign_type="browse_abandonment"
    )
    
    variables = await builder.build(builder_context)
    print(f"\nVariables from builder:")
    print(f"  brand_tone: {variables.get('brand_tone')}")
    print(f"  greeting_line: {variables.get('greeting_line')}")
    print(f"  brand_color: {variables.get('brand_color')}")

if __name__ == "__main__":
    asyncio.run(test_brand_tone_full())
