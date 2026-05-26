#!/usr/bin/env python3
"""
Test script to verify brand_tone is correctly retrieved from store.
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID

async def test_brand_tone():
    from app.services.database_service import db_service
    from app.services.context_assembler import ContextAssembler
    
    # Test store ID from the user's query
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    # Get store directly
    store = await db_service.get_store(store_id)
    print(f"Store from database:")
    print(f"  id: {store.id}")
    print(f"  brand_tone: {store.brand_tone}")
    print(f"  type of brand_tone: {type(store.brand_tone)}")
    print()
    
    # Test _safe_get_attr
    assembler = ContextAssembler(db_service)
    brand_tone = assembler._safe_get_attr(store, 'brand_tone')
    print(f"brand_tone via _safe_get_attr: {brand_tone}")
    print()
    
    # Test building store context
    store_context = await assembler._build_store_context(store_id)
    print(f"Store context from _build_store_context:")
    for key, value in store_context.items():
        print(f"  {key}: {value}")

if __name__ == "__main__":
    asyncio.run(test_brand_tone())
