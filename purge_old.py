"""Purge dateless candidates from the research bank."""
import sqlite3

DB_PATH = r"C:\Users\Yeyian PC\Videos\ContentBot\lre.db"
conn = sqlite3.connect(DB_PATH)

c = conn.execute(
    "DELETE FROM cm_research_candidates WHERE source_published_at = '' OR source_published_at IS NULL"
)
print(f"Purged {c.rowcount} dateless candidates")
conn.commit()

total = conn.execute("SELECT COUNT(*) FROM cm_research_candidates").fetchone()[0]
print(f"Remaining: {total}")
conn.close()
