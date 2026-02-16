"""Test Phase B feedback loop functionality."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from dotenv import load_dotenv
load_dotenv()

from core.content_manager.db import CMDatabase
from core.content_manager.research_feedback import ResearchFeedback

def test_feedback_loop():
    db = CMDatabase()
    fb = ResearchFeedback(db)
    
    print(f"DB path: {db.db_path}\n")
    print("Testing Phase B feedback loop...\n")
    
    # Test 1: Get source performance
    print("1. Source performance (last 30 days):")
    sources = fb.get_source_performance(days_back=30)
    for s in sources[:10]:
        print(f"   {s['source_name'][:30]:30s} | {s['total_candidates']:3d} candidates | {s['promoted']:2d} promoted | {s['hit_rate']*100:.0f}%")
    print(f"\n   Total sources with 3+ candidates: {len(sources)}")
    
    # Test 2: Get top sources
    print("\n2. Top sources (hit rate >= 20%, min 3 candidates):")
    top = fb.get_top_sources(min_candidates=3, min_hit_rate=0.2)
    for s in top[:10]:
        print(f"   {s['source_name'][:30]:30s} | {s['hit_rate']*100:.0f}% hit rate | {s['promoted']} promoted")
    print(f"   → {len(top)} sources qualify for VIP consideration")
    
    # Test 3: Get underperforming sources
    print("\n3. Underperforming sources (hit rate <= 5%, min 3 candidates):")
    under = fb.get_underperforming_sources(max_hit_rate=0.05, min_candidates=3)
    for s in under[:10]:
        print(f"   {s['source_name'][:30]:30s} | {s['hit_rate']*100:.0f}% hit rate | {s['total_candidates']} candidates")
    print(f"   → {len(under)} sources underperforming")
    
    # Test 4: Feedback summary
    print("\n4. Feedback summary:")
    summary = fb.get_feedback_summary(days_back=30)
    print(f"   Total candidates: {summary.get('total_candidates', 0)}")
    print(f"   Total promoted: {summary.get('total_promoted', 0)}")
    print(f"   Overall hit rate: {summary.get('overall_hit_rate', 0)*100:.1f}%")
    print(f"   Recommendations:")
    for rec in summary.get('recommendations', []):
        print(f"     → {rec}")
    
    print("\n✅ Phase B feedback loop working!")

if __name__ == "__main__":
    test_feedback_loop()
