"""Debug test for app credit creation"""
import asyncio
import sys
import traceback
from sqlalchemy.orm import Session
from app.db import engine
from app.models.store_sqlalchemy import Store
from app.services.shopify_billing_service import ShopifyBillingService

async def test_create_app_credit_debug():
    print("=== Debug: App Credit Creation ===")
    
    with Session(engine) as session:
        store = session.query(Store).filter(
            Store.platform_store_id.isnot(None)
        ).filter(
            Store.platform_store_id.regexp_match('^[0-9]+$')
        ).first()
        
        if not store:
            print("No store found")
            return False
        
        print(f"Store: {store.domain}")
        print(f"Platform Store ID: {store.platform_store_id}")
        
        # Get shop ID
        shop_id = await ShopifyBillingService._get_partners_shop_id(store)
        print(f"Shop ID: {shop_id}")
        
        # Try to create credit directly via Partner API
        try:
            from app.core.config import settings
            
            graphql_mutation = """
            mutation AppCreditCreate(
                $appId: ID!,
                $shopId: ID!,
                $description: String!,
                $amount: MoneyInput!,
                $test: Boolean
            ) {
                appCreditCreate(
                    appId: $appId,
                    shopId: $shopId,
                    description: $description,
                    amount: $amount,
                    test: $test
                ) {
                    appCredit {
                        id
                        amount {
                            amount
                            currencyCode
                        }
                        test
                    }
                    userErrors {
                        field
                        message
                    }
                }
            }
            """
            
            variables = {
                "appId": settings.SHOPIFY_PARTNER_APP_ID,
                "shopId": shop_id,
                "description": "Test app credit via Partner API",
                "amount": {
                    "amount": "1.00",
                    "currencyCode": store.currency or "USD"
                },
                "test": True
            }
            
            print(f"\nApp ID: {settings.SHOPIFY_PARTNER_APP_ID}")
            print(f"Variables: {variables}")
            
            result = await ShopifyBillingService._make_partner_graphql_request(
                query=graphql_mutation,
                variables=variables,
                log_request=True
            )
            
            print(f"\nResult: {result}")
            return True
            
        except Exception as e:
            print(f"\nError: {e}")
            traceback.print_exc()
            return False

if __name__ == "__main__":
    success = asyncio.run(test_create_app_credit_debug())
    sys.exit(0 if success else 1)
