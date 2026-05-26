"""Test aiohttp connectivity to Shopify"""
import asyncio
import aiohttp

async def test_aiohttp():
    print("=== Testing aiohttp connectivity ===")
    
    # Test basic HTTPS connection
    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get("https://partners.shopify.com") as response:
                print(f"Status: {response.status}")
                print("aiohttp basic connection: SUCCESS")
    except Exception as e:
        print(f"aiohttp basic connection: FAILED - {e}")

if __name__ == "__main__":
    asyncio.run(test_aiohttp())
