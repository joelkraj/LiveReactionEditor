"""Quick debug: 20 candidates only"""
import sys, os
from dotenv import load_dotenv
load_dotenv()
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from core.content_manager.db import CMDatabase
from core.content_manager.research_agent import ResearchAgent
from core.content_manager.scraper_adapter import ScraperAdapter
import asyncio

async def test_small():
    print("=== SMALL BATCH TEST (20 candidates) ===\n")

    db = CMDatabase(r'C:\Users\Yeyian PC\videos\contentbot\lre.db')
    scraper = ScraperAdapter()
    agent = ResearchAgent(db, scraper=scraper)

    result = await agent.run_longform(
        queries=['mrbeast'],
        quota=20,
        max_age_hours=720,  # 30 days
    )

    print(f"\n=== RESULT ===")
    print(f"Banked: {result.get('banked', 0)}")
    print(f"Stage1_2_passed: {result.get('stage1_2_passed', 0)}")
    print(f"Vibe_checked: {result.get('vibe_checked', 0)}")

asyncio.run(test_small())
