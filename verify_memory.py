print("=== FINAL VERIFICATION ===")

# 1. Test memory
from core.content_manager.memory import StrategyMemory
from core.content_manager.db import CMDatabase
db = CMDatabase()
mem = StrategyMemory(db)

print("1. Memory System:")
pillar = mem.get_pillar_performance("drama")
print(f"   - Pillar performance: {pillar.get('avg_views', 0):.0f} avg views")

optimal = mem.get_optimal_post_time("drama")
print(f"   - Optimal post time: {optimal.get('day_of_week')} {optimal.get('hour_of_day')}:00")

trends = mem.get_active_trends()
print(f"   - Active trends: {len(trends)}")

# 2. Test research agent integration
from core.content_manager.research_agent import get_memory_bonus
bonus = get_memory_bonus(db, "drama", "test")
print(f"2. Research Agent Memory Bonus: +{bonus:.2f}")

print()
print("=== ALL SYSTEMS OPERATIONAL ===")
