"""
Nightly Research — auto-generates queries from context and runs research.

Runs at CM_NIGHTLY_RESEARCH_HOUR (default 5 AM) to have candidates ready
when the user wakes up.

Workflow:
  1. Load analytics + channel context
  2. Ask strategist to generate research queries based on:
     - Channel performance data
     - Content gaps
     - Recent trends
  3. Run research for longform and shorts with generated queries
  4. Store candidates in DB
"""

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .db import CMDatabase
from .research_agent import ResearchAgent
from .apify_adapter import ApifyAdapter
from .strategist import get_system_state

log = logging.getLogger(__name__)


def _generate_research_queries(
    db: CMDatabase,
    workspace_path: str,
) -> Dict[str, List[str]]:
    """Ask strategist to generate research queries from context.

    Returns:
        {"longform": ["query1", "query2", ...], "shorts": ["query1", "query2", ...]}
    """
    try:
        from core.ai_client import get_client

        # Gather context
        state = get_system_state(db, workspace_path)

        # Build prompt
        prompt = """You are a content research strategist. Generate research queries for specific content pillars.

CONTEXT:
{context}

IMPORTANT GUIDELINES:
- Focus on US/UK content sources and creators (avoid India-heavy queries unless specifically requested)
- Use geographic modifiers like "USA", "America", "UK", "Britain" in queries when appropriate
- Prioritize queries that match your channel's best-performing content (check the context)
- Avoid generic/vague queries that pull low-quality or irrelevant content

TASK:
1. Generate 5 queries for EACH Longform Pillar:
   - Finance/Business
   - Tech/AI
   - Drama/News
2. Generate 5 queries for EACH Shorts Vibe:
   - Satisfying/Oddly Satisfying
   - Funny/Fails
   - Mind-blowing Facts/Stories

Use modifiers like "USA", "America", "UK", "American", "British" to focus on English-speaking content.

OUTPUT JSON ONLY:
{
  "longform": {
    "Finance": ["query1", ...],
    "Tech": ["query1", ...],
    "Drama": ["query1", ...]
  },
  "shorts": {
    "Satisfying": ["query1", ...],
    "Funny": ["query1", ...],
    "Facts": ["query1", ...]
  }
}
"""

        client = get_client()
        response = client.chat(task="routine", prompt=prompt, context=state)

        # Parse response
        import json
        try:
            # Clean markdown
            text = response.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            
            result = json.loads(text)
            return result
            
        except (json.JSONDecodeError, ValueError) as e:
            log.warning("Failed to parse strategist response: %s", e)
            return _get_fallback_queries()
            
    except Exception as e:
        log.error("Failed to generate research queries: %s", e)
        return _get_fallback_queries()

def _get_fallback_queries() -> Dict[str, Any]:
    """Fallback queries if strategist fails — US-focused defaults."""
    return {
        "longform": {
            "Finance": ["USA stock market", "american business scandal", "crypto fraud exposed"],
            "Tech": ["silicon valley drama", "AI controversy USA", "tech company news"],
            "Drama": ["youtuber scandal USA", "twitch streamer controversy", "american influencer drama"]
        },
        "shorts": {
            "Satisfying": ["oddly satisfying USA", "satisfying viral"],
            "Funny": ["funny fails USA", "try not to laugh american"],
            "Facts": ["crazy facts viral USA", "mind blowing facts"]
        }
    }


async def run_nightly_research(
    db: CMDatabase,
    workspace_path: str,
    apify: Optional[ApifyAdapter] = None,
) -> Dict[str, Any]:
    """Run the nightly research pipeline.

    Returns summary dict with results for longform and shorts.
    """
    log.info("Starting nightly research...")

    # Step 1: Generate queries from context
    log.info("Step 1: Generating research queries from context...")
    queries = _generate_research_queries(db, workspace_path)
    log.info("Generated %d longform queries, %d shorts queries",
             len(queries["longform"]), len(queries["shorts"]))

    # Step 2: Run research for each category
    # Pass workspace_path to ResearchAgent so it can init ContentFilter
    agent = ResearchAgent(db, apify=apify, workspace_path=workspace_path)

    results = {
        "longform": {},
        "shorts": {},
        "total_new": 0,
        "errors": [],
    }

    # Longform research (Pillared)
    try:
        log.info("Step 2a: Running longform research (Pillared)...")
        results["longform"] = await agent.run_pillared_research(
            mode="longform",
            pillar_queries=queries["longform"],
            account_id=None
        )
        log.info("Longform research complete: %d new candidates",
                 results["longform"].get("total_stored", 0))
        results["total_new"] += results["longform"].get("total_stored", 0)
    except Exception as e:
        log.error("Longform research failed: %s", e)
        results["errors"].append(f"Longform: {str(e)}")

    # Shorts research (Pillared)
    try:
        log.info("Step 2b: Running shorts research (Pillared)...")
        # Shorts runs on both YT and TikTok by default in ResearchAgent
        results["shorts"] = await agent.run_pillared_research(
            mode="shorts",
            pillar_queries=queries["shorts"],
            account_id=None
        )
        log.info("Shorts research complete: %d new candidates",
                 results["shorts"].get("total_stored", 0))
        results["total_new"] += results["shorts"].get("total_stored", 0)
    except Exception as e:
        log.error("Shorts research failed: %s", e)
        results["errors"].append(f"Shorts: {str(e)}")

    log.info("Nightly research complete. Total new candidates: %d", results["total_new"])
    return results


def should_run_nightly_research() -> bool:
    """Check if nightly research is enabled."""
    return os.getenv("CM_NIGHTLY_RESEARCH", "false").lower() == "true"


def get_nightly_research_hour() -> int:
    """Get the hour to run nightly research (default 5 AM)."""
    try:
        return int(os.getenv("CM_NIGHTLY_RESEARCH_HOUR", "5"))
    except ValueError:
        return 5


def is_nightly_research_time() -> bool:
    """Check if current time is within the nightly research hour."""
    if not should_run_nightly_research():
        return False

    target_hour = get_nightly_research_hour()
    now = datetime.now(timezone.utc)
    return now.hour == target_hour


async def main(workspace_path: str):
    """Entry point for nightly research job."""
    if not should_run_nightly_research():
        log.info("Nightly research is disabled (CM_NIGHTLY_RESEARCH=false)")
        return

    if not is_nightly_research_time():
        log.info("Not yet time for nightly research (hour: %d)", get_nightly_research_hour())
        return

    log.info("Running nightly research for workspace: %s", workspace_path)

    db = CMDatabase()
    apify = ApifyAdapter()

    try:
        results = await run_nightly_research(db, workspace_path, apify)
        log.info("Nightly research results: %s", results)
    except Exception as e:
        log.error("Nightly research failed: %s", e)
        raise


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m core.content_manager.nightly_research <workspace_path>")
        sys.exit(1)

    workspace_path = sys.argv[1]
    asyncio.run(main(workspace_path))
