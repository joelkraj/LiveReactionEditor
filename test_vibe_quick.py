"""Quick test of vibe check with increased max_tokens."""
import asyncio, sys, json
sys.stdout.reconfigure(encoding='utf-8')

from dotenv import load_dotenv
load_dotenv()
from core.ai_client import reset_client
reset_client()
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.db import CMDatabase

async def test():
    db = CMDatabase()
    agent = ResearchAgent(db)
    
    # Test vibe check on a fake candidate
    candidate = {
        "source_title": "Streamer Gets CAUGHT Lying About Donations",
        "source_channel": "DramaAlert",
        "source_views": 2500000,
        "likes": 80000,
        "comments": 15000,
        "controversy_ratio": 0.006,
        "trigger_score": 8,
        "source_duration_seconds": 720,
        "source_url": "https://www.youtube.com/watch?v=fake123",
    }
    
    score = await agent._ai_vibe_check(candidate)
    print(f"Score: {score}")

asyncio.run(test())
