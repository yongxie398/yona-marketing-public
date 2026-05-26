"""Test campaign performance function"""
import sys
import asyncio
sys.path.insert(0, r'e:\workspaces\ai_revenue_agent\yona-marketing\backend')

async def test_campaign_performance():
    try:
        from app.services.database_service import DatabaseService
        
        # Test with a store ID
        store_id = "c26c1dad-faea-428e-8c88-6992b48e6135"
        result = await DatabaseService.get_campaign_performance(store_id)
        print(f"SUCCESS: {result}")
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

asyncio.run(test_campaign_performance())
