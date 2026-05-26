import asyncio
import sys
sys.path.insert(0, '.')

from app.services.campaign_scheduler import campaign_scheduler

async def run_once():
    await campaign_scheduler._process_scheduled_campaigns()

if __name__ == "__main__":
    asyncio.run(run_once())
