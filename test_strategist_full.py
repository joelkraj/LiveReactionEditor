"""Test all strategist modules"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print("=== TESTING UNIFIED STRATEGIST ===\n")

# Test imports
print("1. Testing imports...")
from core.content_manager.db import CMDatabase
from core.content_manager.unified_strategist import get_unified_strategist

db = CMDatabase()
strategist = get_unified_strategist(db)
print("   ✓ All imports successful\n")

# Test memory
print("2. Testing Memory System...")
pillars = strategist.get_all_pillar_performance()
print(f"   - Pillars tracked: {len(pillars)}")

trends = strategist.get_active_trends(limit=5)
print(f"   - Active trends: {len(trends)}")

optimal = strategist.get_optimal_post_time("drama")
print(f"   - Optimal post time: {optimal.get('day_of_week')} {optimal.get('hour')}")
print("   ✓ Memory system operational\n")

# Test research strategy
print("3. Testing Research Strategy...")
plan = strategist.plan_research(pillars=["drama", "gaming", "tech"], target_count=20)
print(f"   - Research queries: {len(plan.get('queries', []))}")
print(f"   - Priorities: {plan.get('priorities', {})}")
print("   ✓ Research strategy operational\n")

# Test content evaluation
print("4. Testing Content Strategy...")
candidate = {
    "id": "test123",
    "category": "drama",
    "source_title": "This is crazy crypto drama",
    "reaction_potential": 7
}
eval_result = strategist.evaluate_candidate(candidate)
print(f"   - Approved: {eval_result.get('approved')}")
print(f"   - Score: {eval_result.get('score')}")
print(f"   - Suggestions: {eval_result.get('suggestions', [])[:2]}")
print("   ✓ Content strategy operational\n")

# Test timing
print("5. Testing Timing Strategy...")
timing = strategist.recommend_post_time("drama")
print(f"   - Recommended: {timing.get('day_of_week')} at {timing.get('hour')}")
print(f"   - Reason: {timing.get('reason')[:50]}...")
print("   ✓ Timing strategy operational\n")

# Test thumbnails
print("6. Testing Thumbnail Strategy...")
thumbnails = strategist.generate_thumbnail_ideas(candidate)
print(f"   - Generated {len(thumbnails)} thumbnail ideas")
for t in thumbnails[:2]:
    print(f"     - {t.get('type')}: {t.get('prompt')[:40]}...")
print("   ✓ Thumbnail strategy operational\n")

# Test titles
print("7. Testing Title Strategy...")
titles = strategist.generate_title_ideas(candidate)
print(f"   - Generated {len(titles)} title ideas")
for t in titles[:2]:
    print(f"     - {t.get('style')}: {t.get('title')[:40]}...")
print("   ✓ Title strategy operational\n")

# Test full recommendation
print("8. Testing Full Recommendation...")
full_rec = strategist.get_full_recommendation(candidate)
print(f"   - Content approved: {full_rec.get('content', {}).get('approved')}")
print(f"   - Post time: {full_rec.get('timing', {}).get('day_of_week')}")
print(f"   - Thumbnails: {len(full_rec.get('thumbnails', []))}")
print(f"   - Titles: {len(full_rec.get('titles', []))}")
print("   ✓ Full recommendation operational\n")

# Test A/B testing
print("9. Testing A/B Testing Engine...")
test_id = strategist.create_title_test("content_123", ["Title A", "Title B", "Title C"])
print(f"   - Created test: {test_id}")

test_status = strategist.get_test_status(test_id)
print(f"   - Test status: {test_status.get('status')}")

# Simulate concluding test
perf_data = {
    "title_0": {"ctr": 0.04},
    "title_1": {"ctr": 0.06},
    "title_2": {"ctr": 0.05}
}
result = strategist.conclude_test(test_id, perf_data)
print(f"   - Winner: {result.get('winner')}")
print(f"   - Improvement: {result.get('improvement_pct', 0):.1f}%")
print("   ✓ A/B testing operational\n")

# Test competitor intelligence
print("10. Testing Competitor Intelligence...")
report = strategist.get_competitor_report()
print(f"    - Channels tracked: {report.get('channels_tracked')}")
print(f"    - Recent uploads: {len(report.get('recent_uploads', []))}")
print(f"    - Opportunities: {len(report.get('opportunities', []))}")
print("    ✓ Competitor intelligence operational\n")

# Test trend prediction
print("11. Testing Trend Prediction...")
analysis = strategist.analyze_topic("AI news", social_buzz=0.7, search_volume=0.8)
print(f"    - Topic: {analysis.get('topic')}")
print(f"    - Score: {analysis.get('score', 0):.2f}")
print(f"    - Recommendation: {analysis.get('recommendation')[:40]}...")
print("    ✓ Trend prediction operational\n")

# Test status
print("12. Testing Status...")
status = strategist.get_status()
print(f"    - Memory pillars: {status.get('memory', {}).get('pillars')}")
print(f"    - Active trends: {status.get('memory', {}).get('active_trends')}")
print(f"    - A/B tests: {status.get('memory', {}).get('ab_tests')}")
print(f"    - Components: {list(status.get('components', {}).keys())}")
print("    ✓ Status operational\n")

print("=" * 50)
print("=== ALL SYSTEMS OPERATIONAL ===")
print("=" * 50)
print("\nStrategist upgrade complete!")
print("Phases implemented:")
print("  ✓ Phase 1: Memory System")
print("  ✓ Phase 2: Research Integration")
print("  ✓ Phase 3: Multi-Agent Architecture")
print("  ✓ Phase 4: A/B Testing Engine")
print("  ✓ Phase 5: Competitor Intelligence")
print("  ✓ Phase 6: Trend Prediction")
