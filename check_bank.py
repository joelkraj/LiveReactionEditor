"""Check the research candidate bank in lre.db."""
import sqlite3

DB_PATH = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

# Total count
total = conn.execute("SELECT COUNT(*) FROM cm_research_candidates").fetchone()[0]
print(f"=== Candidate Bank: {total} total candidates ===\n")

# Top 20 by views
print("Top 20 by views:")
print("-" * 100)
rows = conn.execute("""
    SELECT id, source_url, source_title, source_views, source_channel, 
           source_duration_seconds, status, goldilocks_score
    FROM cm_research_candidates 
    ORDER BY source_views DESC 
    LIMIT 20
""").fetchall()

for r in rows:
    views = f"{r['source_views']:>12,}"
    dur = f"{r['source_duration_seconds']:>6.0f}s"
    score = f"{r['goldilocks_score']:>5.1f}"
    status = f"{r['status']:>10}"
    title = (r['source_title'] or '?')[:50]
    channel = (r['source_channel'] or '?')[:20]
    print(f"  {views} views | {dur} | score={score} | {status} | {channel:20} | {title}")

# Count by status
print("\nBy status:")
for row in conn.execute("SELECT status, COUNT(*) as cnt FROM cm_research_candidates GROUP BY status"):
    print(f"  {row['status']}: {row['cnt']}")

# Check URLs
print("\nSample URLs (first 3):")
for row in conn.execute("SELECT source_url FROM cm_research_candidates LIMIT 3"):
    print(f"  {row['source_url']}")

conn.close()
