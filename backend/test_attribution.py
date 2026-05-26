"""
Test attribution for order 6977445527840
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID
from app.services.attribution_service import AttributionService

async def test_attribution():
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    order_id = "6977445527840"  # External order ID
    
    print('='*80)
    print('TESTING ATTRIBUTION')
    print('='*80)
    print(f'Store ID: {store_id}')
    print(f'Order ID: {order_id}')
    print('='*80)
    
    try:
        result = await AttributionService.attribute_order_to_message(order_id, store_id)
        
        if result:
            print('\n✓ Attribution successful!')
            print(f'Result: {result}')
        else:
            print('\n✗ Attribution returned None')
            print('  Possible reasons:')
            print('  - Order not found')
            print('  - No clicked message within 7 days')
            print('  - Already attributed')
            
    except Exception as e:
        print(f'\n✗ Attribution failed with error: {e}')
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_attribution())
