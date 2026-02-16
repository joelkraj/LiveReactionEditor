"""Test recency filter - verify 48h window is enforced."""
import asyncio
import os
import sys
import json
import logging
from datetime import datetime, timedelta, timezone

sys.stdout.reconfigure(encoding='utf-8')
logging.basicConfig(level=logging.INFO, format='%(message)s', force=True)

from dotenv import load_dotenv
load_dotenv()

from core.content_manager.research_agent import ResearchAgent, MAX_AGE_DAYS, LONGFORM_DEFAULTS
from core.content_manager.db import CMDatabase
from core.content_manager.scraper_adapter import ScraperAdapter

def test_recency_logic():
    """Test the _is_too_old static method."""
    log = logging.getLogger("test")
    
    # Config says 48 hours
    config_hours = LONGFORM_DEFAULTS.get("max_age_hours", 0)
    log.info(f"Config max_age_hours: {config_hours}")
    log.info(f"MAX_AGE_DAYS fallback: {MAX_AGE_DAYS}")
    
    # Test various dates - use LOCAL time to match _is_too_old behavior
    now = datetime.now()  # Local time, not UTC
    
    test_cases = [
        ("1 hour ago", now - timedelta(hours=1), False),
        ("24 hours ago", now - timedelta(hours=24), False),
        ("47 hours ago", now - timedelta(hours=47), False),
        ("49 hours ago", now - timedelta(hours=49), True),  # Should be rejected
        ("3 days ago", now - timedelta(days=3), True),
        ("7 days ago", now - timedelta(days=7), True),
        ("21 days ago (Lacari)", now - timedelta(days=21), True),  # The case Joel found
        ("30 days ago", now - timedelta(days=30), True),
    ]
    
    log.info("\nRecency filter tests (48h window):")
    all_passed = True
    for name, date, expected_reject in test_cases:
        date_str = date.strftime("%Y-%m-%dT%H:%M:%SZ")
        is_old = ResearchAgent._is_too_old(date_str, config_hours)
        status = "REJECT" if is_old else "KEEP"
        expected = "REJECT" if expected_reject else "KEEP"
        passed = (is_old == expected_reject)
        if not passed:
            all_passed = False
        log.info(f"  {name}: {status} (expected: {expected}) {'OK' if passed else 'FAIL'}")
    
    return all_passed

if __name__ == '__main__':
    result = test_recency_logic()
    print(f"\n{'All tests passed!' if result else 'SOME TESTS FAILED'}")
