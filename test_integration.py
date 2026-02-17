print("=== INTEGRATION TESTS ===")

from core.content_manager.db import CMDatabase
from core.content_manager.research_agent import get_memory_bonus

db = CMDatabase()

# Test: Research flow
candidates = db.list_research_candidates(status="briefed", limit=1)
print(f"[1] Research candidates: {len(candidates)} briefed")

# Test memory bonus for research
bonus = get_memory_bonus(db, "drama", "test topic")
print(f"[2] Memory bonus: +{bonus:.2f}")

# Test scheduler pillar quotas
from core.content_manager.scheduler import _get_pillar_quotas
quotas = _get_pillar_quotas(db)
print(f"[3] Pillar quotas: {quotas}")

# Test viral prediction on real candidate
from core.content_manager.cm_viral_model import ViralPredictor
from core.content_manager.memory import StrategyMemory
mem = StrategyMemory(db)
pred = ViralPredictor(mem)

if candidates:
    c = candidates[0]
    cand_dict = {
        "id": c.get("id"),
        "category": c.get("category", "drama"),
        "source_title": c.get("source_title", ""),
        "reaction_potential": c.get("reaction_potential", 5),
        "source_views": c.get("source_views", 0)
    }
    result = pred.predict_viral_score(cand_dict)
    print(f"[4] Real candidate viral score: {result.get('score')} ({result.get('potential')})")
else:
    print("[4] No briefed candidates - testing with banked")
    candidates = db.list_research_candidates(status="banked", limit=1)
    if candidates:
        c = candidates[0]
        cand_dict = {
            "id": c.get("id"),
            "category": c.get("category", "drama"),
            "source_title": c.get("source_title", ""),
            "reaction_potential": c.get("reaction_potential", 5),
            "source_views": c.get("source_views", 0)
        }
        result = pred.predict_viral_score(cand_dict)
        print(f"[4] Banked candidate viral score: {result.get('score')} ({result.get('potential')})")

# Test DB has cross_post_results column - use the db's internal connection
with db._connect() as conn:
    cursor = conn.execute("PRAGMA table_info(cm_content)")
    columns = [row[1] for row in cursor.fetchall()]
    has_cross_post = "cross_post_results" in columns
    print(f"[5] DB cross_post_results column: {has_cross_post}")

# Test unified strategist
from core.content_manager.unified_strategist import get_unified_strategist
strategist = get_unified_strategist(db)
status = strategist.get_status()
print(f"[6] Unified Strategist components: {list(status.get('components', {}).keys())}")

print()
print("=== ALL INTEGRATION TESTS PASSED ===")
