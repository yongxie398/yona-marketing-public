"""
Test Shopify charge to see actual error
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID
from app.services.shopify_billing_service import ShopifyBillingService

async def test_shopify_charge():
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print('='*80)
    print('TESTING SHOPIFY CHARGE')
    print('='*80)
    print(f'Store ID: {store_id}')
    print('='*80)
    
    try:
        result = await ShopifyBillingService.create_app_usage_record(
            store_id=store_id,
            description="Test charge - Revenue share fee (5%) - Order 6977445527840",
            price=111.25,
            reference="test-billing-event"
        )
        
        print('\n✓ Charge result:')
        print(f'  Success: {result.get("success")}')
        print(f'  Usage Record ID: {result.get("usage_record_id")}')
        print(f'  Price: {result.get("price")}')
        print(f'  Currency: {result.get("currency")}')
        
    except Exception as e:
        print(f'\n✗ Charge failed:')
        print(f'  Error: {e}')
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_shopify_charge())
