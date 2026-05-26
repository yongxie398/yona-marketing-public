"""Test database service import"""
import sys
sys.path.insert(0, r'e:\workspaces\ai_revenue_agent\yona-marketing\backend')

try:
    from app.services.database_service import DatabaseService
    print("DatabaseService import: OK")
    
    # Test that get_campaign_performance method exists
    if hasattr(DatabaseService, 'get_campaign_performance'):
        print("get_campaign_performance method exists: OK")
    else:
        print("ERROR: get_campaign_performance method NOT FOUND")
        
except Exception as e:
    print(f"Import error: {e}")
    import traceback
    traceback.print_exc()
