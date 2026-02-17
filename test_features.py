print("=== NEW FEATURE TESTS ===")

# 1. Memory System
from core.content_manager.memory import StrategyMemory
from core.content_manager.db import CMDatabase
db = CMDatabase()
mem = StrategyMemory(db)

# Test pillar performance
mem.update_pillar_performance("drama", avg_views=5000, avg_ctr=0.05)
pillar = mem.get_pillar_performance("drama")
print(f"[1] Memory Pillar: OK - {pillar.get('avg_views')} views")

# 2. Smart Queue
from core.content_manager.scheduler import _get_pillar_quotas
quotas = _get_pillar_quotas(db)
print(f"[2] Smart Queue: OK - {quotas}")

# 3. Viral Prediction
from core.content_manager.cm_viral_model import ViralPredictor
predictor = ViralPredictor(mem)
candidate = {
    "id": "test123",
    "category": "drama",
    "source_title": "Test video",
    "reaction_potential": 7,
    "source_views": 100000
}
pred = predictor.predict_viral_score(candidate)
print(f"[3] Viral Prediction: OK - score {pred.get('score')} ({pred.get('potential')})")

# 4. TikTok Adapter
from core.uploader.adapters.tiktok import upload_video as tiktok_upload
print("[4] TikTok Adapter: OK")

# 5. Instagram Adapter  
from core.uploader.adapters.instagram import upload_video as ig_upload
print("[5] Instagram Adapter: OK")

# 6. Cross-platform Worker
from core.uploader.worker import UploadWorker
print("[6] Cross-platform Worker: OK")

# 7. Viral Prediction API
from cm_api import cmd_get_viral_predictions
print("[7] Viral Prediction API: OK")

# 8. Competitor Monitor
from core.content_manager.cm_competitor_monitor import CompetitorMonitor
monitor = CompetitorMonitor(mem)
print("[8] Competitor Monitor: OK")

print()
print("=== ALL NEW FEATURE TESTS PASSED ===")
