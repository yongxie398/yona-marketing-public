"""
Test script to run Shopify GraphQL introspection query for CheckoutProfile type.
Fetches access token from database for yona-test-2 store.
"""

import asyncio
import aiohttp
import os
import sys
from dotenv import load_dotenv

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Load environment variables
load_dotenv()

# Database connection
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"
)

# Shopify store domain
SHOPIFY_STORE_DOMAIN = "yona-test-2.myshopify.com"


async def get_store_access_token():
    """Fetch access token from database for yona-test-2 store."""
    try:
        engine = create_engine(DATABASE_URL)
        Session = sessionmaker(bind=engine)
        session = Session()

        query = text("""
            SELECT access_token, domain, platform_store_id
            FROM stores
            WHERE domain = :domain
            LIMIT 1
        """)

        result = session.execute(query, {"domain": SHOPIFY_STORE_DOMAIN}).fetchone()
        session.close()

        if result:
            return result[0]  # access_token
        else:
            print(f"❌ Store '{SHOPIFY_STORE_DOMAIN}' not found in database")
            return None

    except Exception as e:
        print(f"❌ Database error: {e}")
        return None


async def run_introspection():
    """Run introspection query for CheckoutProfile type."""

    print("🔍 Fetching access token from database...")
    access_token = await get_store_access_token()

    if not access_token:
        print("❌ Could not retrieve access token from database")
        print("\nPlease provide the access token manually:")
        print("1. Set SHOPIFY_ACCESS_TOKEN environment variable, or")
        print("2. Hardcode it in this script temporarily")
        return

    print(f"✅ Access token retrieved (length: {len(access_token)})")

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
        "X-Shopify-Access-Token": access_token,
        "Content-Type": "application/json",
    }

    print(f"\n🔍 Running introspection query on: {SHOPIFY_STORE_DOMAIN}")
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
