"""
Execute a specific campaign by execution ID
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.services.campaign_scheduler import campaign_scheduler

# The execution ID from the latest pending campaign
EXECUTION_ID = "81d27f63-f4aa-469e-b2cf-17dba0b4465a"


async def execute():
    """Execute the campaign"""
    print("=" * 80)
    print(f"EXECUTING CAMPAIGN: {EXECUTION_ID}")
    print("=" * 80)
    
    try:
        await campaign_scheduler.execute_campaign(EXECUTION_ID)
        print("✅ Campaign executed successfully!")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(execute())
