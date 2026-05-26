"""
Check Shopify subscription status directly
"""
import asyncio
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from uuid import UUID
from app.services.shopify_billing_service import ShopifyBillingService
from app.db import engine
from sqlalchemy.orm import Session
from app.models.multitenancy import Store
from app.models.billing import Subscription

async def check_shopify_subscription():
    store_id = UUID('c0bd2655-f86e-4441-bf59-a7080e72f3e5')
    
    print('='*80)
    print('CHECKING SHOPIFY SUBSCRIPTION STATUS')
    print('='*80)
    print(f'Store ID: {store_id}')
    print('='*80)
    
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status == "active"
        ).first()
        
        if not store or not subscription:
            print("Store or subscription not found")
            return
        
        subscription_id = subscription.shopify_subscription_id or subscription.shopify_recurring_charge_id
        print(f"Store Domain: {store.domain}")
        print(f"Subscription ID: {subscription_id}")
        print(f"Line Item ID: {subscription.shopify_line_item_id}")
        
        # Format the subscription ID as a Shopify GID
        gid = subscription_id
        if not subscription_id.startswith("gid://"):
            gid = f"gid://shopify/AppSubscription/{subscription_id}"
        
        print(f"GID: {gid}")
        
        # Query Shopify for subscription status
        query = """
        query GetSubscription($id: ID!) {
            node(id: $id) {
                ... on AppSubscription {
                    id
                    name
                    status
                    test
                    createdAt
                    currentPeriodEnd
                    lineItems {
                        id
                        plan {
                            pricingDetails {
                                __typename
                                ... on AppUsagePricing {
                                    terms
                                    cappedAmount {
                                        amount
                                        currencyCode
                                    }
                                }
                                ... on AppRecurringPricing {
                                    price {
                                        amount
                                        currencyCode
                                    }
                                    interval
                                }
                            }
                        }
                    }
                }
            }
        }
        """
        
        try:
            response = await ShopifyBillingService._make_graphql_request(
                shop_domain=store.domain,
                access_token=store.access_token,
                query=query,
                variables={"id": gid}
            )
            
            print("\n--- SHOPIFY RESPONSE ---")
            import json
            print(json.dumps(response, indent=2))
            
            subscription_data = response.get("data", {}).get("node", {})
            if subscription_data:
                print(f"\n--- SUBSCRIPTION DETAILS ---")
                print(f"ID: {subscription_data.get('id')}")
                print(f"Name: {subscription_data.get('name')}")
                print(f"Status: {subscription_data.get('status')}")
                print(f"Test: {subscription_data.get('test')}")
                print(f"Created: {subscription_data.get('createdAt')}")
                print(f"Current Period End: {subscription_data.get('currentPeriodEnd')}")
                
                line_items = subscription_data.get("lineItems", [])
                print(f"\n--- LINE ITEMS ({len(line_items)}) ---")
                for item in line_items:
                    pricing = item.get("plan", {}).get("pricingDetails", {})
                    print(f"  Line Item ID: {item.get('id')}")
                    print(f"    Type: {pricing.get('__typename')}")
                    if pricing.get('__typename') == 'AppUsagePricing':
                        capped = pricing.get('cappedAmount', {})
                        print(f"    Capped Amount: {capped.get('amount')} {capped.get('currencyCode')}")
                        print(f"    Terms: {pricing.get('terms')}")
            else:
                print("\n✗ No subscription data returned from Shopify")
                print("  This means the subscription doesn't exist or is not accessible")
                
        except Exception as e:
            print(f"\n✗ Error querying Shopify: {e}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(check_shopify_subscription())
