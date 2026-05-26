"""
Test script to run Shopify GraphQL introspection query for CheckoutProfile type.
"""

import asyncio
import aiohttp
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Shopify credentials - adjust these as needed
SHOPIFY_STORE_DOMAIN = os.getenv("SHOPIFY_STORE_DOMAIN", "yona-test-2.myshopify.com")
SHOPIFY_ACCESS_TOKEN = os.getenv("SHOPIFY_ACCESS_TOKEN")

async def run_introspection():
    """Run introspection query for CheckoutProfile type."""

    if not SHOPIFY_ACCESS_TOKEN:
        print("❌ Error: SHOPIFY_ACCESS_TOKEN not set in environment")
        print("Please set the SHOPIFY_ACCESS_TOKEN environment variable")
        return

    graphql_endpoint = f"https://{SHOPIFY_STORE_DOMAIN}/admin/api/2026-01/graphql.json"

    # Introspection query for CheckoutProfile type
    query = """
    {
      __type(name: "CheckoutProfile") {
        fields {
          name
          type {
            name
            kind
          }
        }
      }
    }
    """

    payload = {"query": query}

    headers = {
        "X-Shopify-Access-Token": SHOPIFY_ACCESS_TOKEN,
        "Content-Type": "application/json",
    }

    print(f"🔍 Running introspection query on: {SHOPIFY_STORE_DOMAIN}")
    print(f"📡 Endpoint: {graphql_endpoint}")
    print("-" * 60)

    try:
        timeout = aiohttp.ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                graphql_endpoint,
                json=payload,
                headers=headers,
            ) as response:

                print(f"📊 Response Status: {response.status}")

                result = await response.json()

                if response.status != 200:
                    print(f"❌ HTTP Error: {response.status}")
                    print(f"Response: {result}")
                    return

                if result.get("errors"):
                    print("❌ GraphQL Errors:")
                    for error in result["errors"]:
                        print(f"  - {error}")
                    return

                # Print the introspection result
                type_data = result.get("data", {}).get("__type")

                if not type_data:
                    print("⚠️  No type data returned. CheckoutProfile type may not exist.")
                    print(f"Full response: {result}")
                    return

                print("\n✅ CheckoutProfile Type Fields:")
                print("=" * 60)

                fields = type_data.get("fields", [])
                if fields:
                    for field in fields:
                        field_name = field.get("name")
                        field_type = field.get("type", {})
                        type_name = field_type.get("name") or field_type.get("kind")
                        print(f"  • {field_name}: {type_name}")
                else:
                    print("  (No fields found)")

                print("\n" + "=" * 60)
                print(f"Total fields: {len(fields)}")

                # Also print raw JSON for reference
                print("\n📄 Raw JSON Response:")
                import json
                print(json.dumps(result, indent=2))

    except asyncio.TimeoutError:
        print("❌ Request timed out")
    except Exception as exc:
        print(f"❌ Unexpected error: {exc}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(run_introspection())
