import os
os.environ["LRE_DB_PATH"] = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

print("=== FINAL INTEGRATION TEST ===")

from core.content_manager.db import CMDatabase
db = CMDatabase()

# Check state
with db._connect() as conn:
    result = conn.execute("SELECT COUNT(*) as c FROM cm_research_candidates WHERE status = ?", ["briefed"]).fetchone()
    print(f"[1] Briefed candidates: {result[0]}")

# Test memory
from core.content_manager.memory import StrategyMemory
mem = StrategyMemory(db)
pillars = mem.get_all_pillar_performance()
print(f"[2] Pillar performance tracked: {len(pillars)}")

# Test viral prediction
from core.content_manager.cm_viral_model import ViralPredictor
pred = ViralPredictor(mem)
cand = {"id": "test", "category": "drama", "source_title": "Test", "reaction_potential": 7, "source_views": 50000}
result = pred.predict_viral_score(cand)
score = result.get("score")
potential = result.get("potential")
print(f"[3] Viral prediction: {score}/100 ({potential})")

# Test scheduler
from core.content_manager.scheduler import _get_pillar_quotas
quotas = _get_pillar_quotas(db)
print(f"[4] Pillar quotas: {quotas}")

# Test cross-post column
with db._connect() as conn:
    cursor = conn.execute("PRAGMA table_info(cm_content)")
    columns = [row[1] for row in cursor.fetchall()]
    has_cross = "cross_post_results" in columns
    print(f"[5] Cross-post column: {has_cross}")

# Test unified strategist
from core.content_manager.unified_strategist import get_unified_strategist
strategist = get_unified_strategist(db)
status = strategist.get_status()
components = list(status.get("components", {}).keys())
print(f"[6] Strategist: {components}")

print()
print("=== ALL TESTS COMPLETE ===")
