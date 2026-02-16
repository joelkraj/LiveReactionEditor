import sqlite3
from core.content_manager.db import CMDatabase

WORKSPACE = "C:\\Users\\Yeyian PC\\Videos\\ContentBot"

print("--- Testing list_research_candidates with limit=None ---")
db = CMDatabase(WORKSPACE)
try:
    # replicate the call that's failing
    db.list_research_candidates(limit=None)
    print("SUCCESS: limit=None worked")
except Exception as e:
    print(f"FAILED: {e}")

print("\n--- Testing list_research_runs with limit=None ---")
try:
    db.list_research_runs(limit=None)
    print("SUCCESS: limit=None worked")
except Exception as e:
    print(f"FAILED: {e}")
