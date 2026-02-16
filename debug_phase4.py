"""Debug Phase 4 filtering - why 0 winners?"""
import sqlite3
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

DB_PATH = r'C:\Users\Yeyian PC\videos\contentbot\lre.db'

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# Get the latest run ID
run = conn.execute('''
    SELECT id FROM cm_research_runs ORDER BY created_at DESC LIMIT 1
''').fetchone()
run_id = run['id']

print(f"=== ANALYZING RUN: {run_id} ===\n")

# Check blacklist for this run specifically
# (We need to trace which candidates were rejected from this run)
print("Checking blacklist for candidates from this run...")

# Get blacklist entries created around the same time as this run
blacklist = conn.execute('''
    SELECT COUNT(*) as cnt FROM cm_research_blacklist
    WHERE created_at >= (SELECT created_at FROM cm_research_runs WHERE id = ?)
''', (run_id,)).fetchone()

print(f"Blacklist entries since run started: {blacklist['cnt']}")

# The issue is that blacklist doesn't track run_id. Let me check the code flow.

# Actually, let me look at what the ContentFilter.filter_candidates() does
# It's in content_filter.py and has strict requirements

print("\n=== CONTENT FILTER REQUIREMENTS ===")
print("- min_velocity: 0.0 (any)")
print("- min_outlier: 1.0 (views >= channel_avg)")
print("- min_duration: 180s (3 min)")
print("- max_duration: 2700s (45 min)")
print("- max_age_hours: 168h (7 days)")
print("- max_results: 100")

print("\n=== THE PROBLEM ===")
print("Phase 4 only considers candidates with source_views > 0")
print("If enrichment failed (views still 0), they won't be checked.")
print("\nYouTube is blocking enrichment with:")
print("- 'Sign in to confirm your age'")
print("- 'Sign in to confirm you're not a bot'")
print("- 'This video is not available'")
print("\nResult: Most candidates have views=0 after enrichment attempt")

conn.close()
