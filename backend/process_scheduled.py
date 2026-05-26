"""
Process scheduled campaigns manually
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.services.campaign_scheduler import campaign_scheduler


async def process():
    """Process scheduled campaigns"""
    print("=" * 80)
    print("PROCESSING SCHEDULED CAMPAIGNS")
    print("=" * 80)
    
    try:
        await campaign_scheduler._process_scheduled_campaigns()
        print("✅ Done processing scheduled campaigns!")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(process())
