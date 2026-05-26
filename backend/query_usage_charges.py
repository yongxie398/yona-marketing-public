"""
Query Shopify to retrieve usage charges for a cancelled store
"""
import os
import asyncio
import sys
import json

# Disable proxy for Shopify API
os.environ.pop("https_proxy", None)
os.environ.pop("http_proxy", None)
os.environ.pop("HTTPS_PROXY", None)
os.environ.pop("HTTP_PROXY", None)

sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

SHOPIFY_API_VERSION = "2024-10"

def get_shopify_api_url(shop_domain: str) -> str:
    return f"https://{shop_domain}/admin/api/{SHOPIFY_API_VERSION}"

async def make_graphql_request(
    shop_domain: str,
    access_token: str,
    query: str,
    variables: dict = None
) -> dict:
    """Make GraphQL request to Shopify Admin API."""
    url = f"{get_shopify_api_url(shop_domain)}/graphql.json"
    headers = {
        "X-Shopify-Access-Token": access_token,
        "Content-Type": "application/json"
    }
    
    payload = {
        "query": query,
        "variables": variables or {}
    }
    
    print(f"URL: {url}")
    
    # Create client without proxy support
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.post(url, headers=headers, json=payload)
        
        print(f"Status: {response.status_code}")
        
        if response.status_code >= 400:
            print(f"Error: {response.text}")
            response.raise_for_status()
        
        result = response.json()
        
        if "errors" in result:
            raise ValueError(f"GraphQL error: {result['errors']}")
        
        return result

async def query_usage_charges():
    store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5'
    
    print('='*80)
    print('QUERYING SHOPIFY USAGE CHARGES FOR CANCELLED STORE')
    print('='*80)
    print(f'Store ID: {store_id}')
    print('='*80)
    
    with Session(engine) as session:
        # Get store info and subscriptions
        result = session.execute(
            text('''SELECT s.domain, s.access_token, 
                           sub.id as local_sub_id, sub.shopify_subscription_id, sub.status
                    FROM stores s
                    LEFT JOIN subscriptions sub ON sub.store_id = s.id
                    WHERE s.id = :store_id'''),
            {'store_id': store_id}
        )
        rows = result.fetchall()
        
        if not rows:
            print("Store not found")
            return
        
        domain = rows[0].domain
        access_token = rows[0].access_token
        
        print(f"Store Domain: {domain}")
        print(f"\n--- LOCAL SUBSCRIPTIONS ({len(rows)}) ---")
        
        total_usage_charges = 0
        total_recurring_charges = 0
        
        for row in rows:
            print(f"\n  Local Sub ID: {row.local_sub_id}")
            print(f"  Shopify Sub ID: {row.shopify_subscription_id}")
            print(f"  Status: {row.status}")
            
            if not row.shopify_subscription_id:
                print("  ✗ No Shopify subscription ID")
                continue
            
            # Format GID
            gid = row.shopify_subscription_id
            if not gid.startswith("gid://"):
                gid = f"gid://shopify/AppSubscription/{gid}"
            
            print(f"  GID: {gid}")
            
            # Query Shopify for this subscription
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
                        returnUrl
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
                print("\n  --- Querying Shopify API ---")
                response = await make_graphql_request(
                    shop_domain=domain,
                    access_token=access_token,
                    query=query,
                    variables={"id": gid}
                )
                
                subscription_data = response.get("data", {}).get("node")
                
                if not subscription_data:
                    print("  ✗ Subscription not found in Shopify")
                    continue
                
                print(f"\n  --- SHOPIFY SUBSCRIPTION DETAILS ---")
                print(f"  Shopify ID: {subscription_data.get('id')}")
                print(f"  Name: {subscription_data.get('name')}")
                print(f"  Status: {subscription_data.get('status')}")
                print(f"  Test Mode: {subscription_data.get('test')}")
                print(f"  Created: {subscription_data.get('createdAt')}")
                print(f"  Current Period End: {subscription_data.get('currentPeriodEnd')}")
                
                line_items = subscription_data.get("lineItems", [])
                print(f"\n    Line Items ({len(line_items)}):")
                
                usage_line_item_id = None
                
                for item in line_items:
                    pricing = item.get("plan", {}).get("pricingDetails", {})
                    typename = pricing.get("__typename")
                    
                    if typename == "AppUsagePricing":
                        print(f"\n      [USAGE PRICING]")
                        capped = pricing.get("cappedAmount", {})
                        print(f"      Capped Amount: {capped.get('amount')} {capped.get('currencyCode')}")
                        print(f"      Terms: {pricing.get('terms')}")
                        usage_line_item_id = item.get("id")
                        print(f"      Line Item ID: {usage_line_item_id}")
                        
                    elif typename == "AppRecurringPricing":
                        print(f"\n      [RECURRING PRICING]")
                        price = pricing.get("price", {})
                        print(f"      Price: {price.get('amount')} {price.get('currencyCode')}")
                        print(f"      Interval: {pricing.get('interval')}")
                        
                        recurring_amount = float(price.get("amount", 0))
                        total_recurring_charges += recurring_amount
                
                # Try to query usage records through the subscription
                if usage_line_item_id:
                    print(f"\n    --- Querying Usage Records ---")
                    
                    # Try using the appUsageRecords field on the subscription
                    usage_query = """
                    query GetUsageRecords($id: ID!) {
                        node(id: $id) {
                            ... on AppSubscription {
                                id
                                lineItems {
                                    id
                                    plan {
                                        pricingDetails {
                                            __typename
                                            ... on AppUsagePricing {
                                                usageRecords(first: 20) {
                                                    edges {
                                                        node {
                                                            id
                                                            description
                                                            price {
                                                                amount
                                                                currencyCode
                                                            }
                                                            createdAt
                                                            referenceId
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    """
                    
                    try:
                        usage_response = await make_graphql_request(
                            shop_domain=domain,
                            access_token=access_token,
                            query=usage_query,
                            variables={"id": gid}
                        )
                        
                        sub_data = usage_response.get("data", {}).get("node", {})
                        items = sub_data.get("lineItems", [])
                        
                        for item in items:
                            pricing = item.get("plan", {}).get("pricingDetails", {})
                            if pricing.get("__typename") == "AppUsagePricing":
                                usage_records = pricing.get("usageRecords", {}).get("edges", [])
                                
                                print(f"\n      Usage Records ({len(usage_records)}):")
                                sub_total = 0
                                for record_edge in usage_records:
                                    record = record_edge.get("node", {})
                                    price = record.get("price", {})
                                    amount = float(price.get("amount", 0))
                                    sub_total += amount
                                    print(f"        - {record.get('description')}")
                                    print(f"          Amount: {price.get('amount')} {price.get('currencyCode')}")
                                    print(f"          Created: {record.get('createdAt')}")
                                    print(f"          Reference ID: {record.get('referenceId')}")
                                    print(f"          ID: {record.get('id')}")
                                
                                total_usage_charges += sub_total
                                print(f"\n      Total Usage Charges: ${sub_total:.2f}")
                    except Exception as e:
                        print(f"      ✗ Error querying usage records: {e}")
                        print(f"        (Usage records may not be available for cancelled subscriptions)")
                        
            except Exception as e:
                print(f"\n  ✗ Error querying Shopify: {e}")
        
        print(f"\n{'='*80}")
        print("SUMMARY")
        print('='*80)
        print(f"Total Local Subscriptions: {len(rows)}")
        print(f"Total Usage Charges: ${total_usage_charges:.2f}")
        print(f"Total Recurring Charges (per interval): ${total_recurring_charges:.2f}")

if __name__ == '__main__':
    asyncio.run(query_usage_charges())
