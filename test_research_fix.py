#!/usr/bin/env python3
"""
Quick test script to verify research filtering fixes.
Tests the relaxed thresholds and fallback mechanism.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from core.content_manager.research_agent import ResearchAgent, LONGFORM_DEFAULTS
from core.content_manager.db import CMDatabase
from core.content_manager.apify_adapter import ApifyAdapter


def test_filtering_defaults():
    """Verify the new filtering defaults are in place."""
    print("Testing filtering defaults...")
    print(f"LONGFORM_DEFAULTS: {LONGFORM_DEFAULTS}")

    assert LONGFORM_DEFAULTS["min_outlier_multiplier"] == 1.5, \
        f"Expected min_outlier_multiplier=1.5, got {LONGFORM_DEFAULTS['min_outlier_multiplier']}"
    assert LONGFORM_DEFAULTS["min_duration_seconds"] == 180, \
        f"Expected min_duration_seconds=180, got {LONGFORM_DEFAULTS['min_duration_seconds']}"
    assert LONGFORM_DEFAULTS["max_duration_seconds"] == 1200, \
        f"Expected max_duration_seconds=1200, got {LONGFORM_DEFAULTS['max_duration_seconds']}"
    assert LONGFORM_DEFAULTS.get("fallback_enabled") == True, \
        "Expected fallback_enabled=True"
    assert LONGFORM_DEFAULTS.get("fallback_outlier_multiplier") == 1.0, \
        "Expected fallback_outlier_multiplier=1.0"

    print("[OK] All filtering defaults are correct!")
    return True


def test_filtering_logic():
    """Test the filtering logic with sample data."""
    print("\nTesting filtering logic with sample data...")

    db = CMDatabase(":memory:")
    agent = ResearchAgent(db)

    # Create sample videos with various characteristics
    sample_videos = [
        {
            "source_url": "https://youtube.com/watch?v=1",
            "source_title": "Video 1 - High Outlier",
            "source_channel": "Test Channel",
            "source_views": 100000,
            "channel_avg_views": 50000,  # 2x outlier
            "source_duration_seconds": 300,  # 5 minutes
        },
        {
            "source_url": "https://youtube.com/watch?v=2",
            "source_title": "Video 2 - Low Outlier",
            "source_channel": "Test Channel",
            "source_views": 30000,
            "channel_avg_views": 50000,  # 0.6x (below threshold)
            "source_duration_seconds": 300,
        },
        {
            "source_url": "https://youtube.com/watch?v=3",
            "source_title": "Video 3 - Too Short",
            "source_channel": "Test Channel",
            "source_views": 100000,
            "channel_avg_views": 50000,  # 2x outlier
            "source_duration_seconds": 120,  # 2 minutes (below 180s)
        },
        {
            "source_url": "https://youtube.com/watch?v=4",
            "source_title": "Video 4 - Too Long",
            "source_channel": "Test Channel",
            "source_views": 100000,
            "channel_avg_views": 50000,  # 2x outlier
            "source_duration_seconds": 1500,  # 25 minutes (above 1200s)
        },
        {
            "source_url": "https://youtube.com/watch?v=5",
            "source_title": "Video 5 - Average Performer",
            "source_channel": "Test Channel",
            "source_views": 50000,
            "channel_avg_views": 50000,  # 1.0x (at threshold)
            "source_duration_seconds": 300,
        },
    ]

    # Test strict filtering
    survivors = agent._filter_longform(sample_videos)
    print(f"Strict filtering: {len(survivors)} survivors out of {len(sample_videos)} videos")

    # Should get videos 1 and 5 (1.5x+ outlier, within duration)
    assert len(survivors) >= 1, "Expected at least 1 survivor from strict filtering"
    assert survivors[0]["source_url"] == "https://youtube.com/watch?v=1", \
        "Expected highest outlier video first"

    # Test fallback filtering (disable strict threshold)
    agent.longform_cfg["min_outlier_multiplier"] = 10.0  # Impossible threshold
    agent.longform_cfg["fallback_enabled"] = True
    survivors_fallback = agent._filter_longform(sample_videos)
    print(f"Fallback filtering: {len(survivors_fallback)} survivors")

    # Should get videos 1 and 5 (1.0x+ outlier, within duration)
    assert len(survivors_fallback) >= 2, "Expected at least 2 survivors from fallback filtering"

    print("[OK] Filtering logic works correctly!")
    return True


async def test_end_to_end():
    """Test a minimal end-to-end research run."""
    print("\nTesting minimal end-to-end research...")

    # Use a file-based database for testing (in-memory has issues with path handling)
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    db = CMDatabase(db_path)
    agent = ResearchAgent(db)

    # Mock apify to return sample data
    class MockApify:
        async def search_youtube(self, queries, max_results=100):
            # Return 5 sample videos
            return [
                {
                    "source_url": f"https://youtube.com/watch?v={i}",
                    "source_title": f"Test Video {i}",
                    "source_channel": "Test Channel",
                    "source_views": 100000 * (i + 1),
                    "channel_avg_views": 50000,
                    "source_duration_seconds": 300,
                }
                for i in range(5)
            ]

    agent.apify = MockApify()

    result = await agent.run_longform(["test query"])
    print(f"Research result: {result}")

    assert result["raw_scraped"] == 5, "Expected 5 raw videos"
    assert result["after_filter"] > 0, "Expected at least 1 filtered video"
    assert result["stored"] > 0, "Expected at least 1 stored candidate"

    print("[OK] End-to-end research works!")
    return True


def main():
    """Run all tests."""
    print("=" * 60)
    print("Research Filtering Fix Verification")
    print("=" * 60)

    try:
        test_filtering_defaults()
        test_filtering_logic()
        asyncio.run(test_end_to_end())

        print("\n" + "=" * 60)
        print("[OK] ALL TESTS PASSED!")
        print("=" * 60)
        print("\nThe research filtering fixes are working correctly:")
        print("  - Relaxed outlier threshold: 1.5x (was 3.0x)")
        print("  - Expanded duration range: 3-20 min (was 4-12 min)")
        print("  - Fallback mechanism: Accepts 1.0x+ if no strict matches")
        print("  - Enhanced logging: Shows filter statistics at each stage")
        return 0

    except AssertionError as e:
        print(f"\n[FAIL] TEST FAILED: {e}")
        return 1
    except Exception as e:
        print(f"\n[ERROR] UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
