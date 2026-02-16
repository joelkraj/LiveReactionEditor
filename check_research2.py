import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Check today's candidates by status
print('=== Today candidates by status ===')
today = conn.execute("SELECT status, COUNT(*) as cnt FROM cm_research_candidates WHERE DATE(created_at) = DATE('now') GROUP BY status").fetchall()
for r in today:
    print(f'  {r[0]}: {r[1]}')

print()
# Check pillar distribution
print('=== By pillar ===')
pillar = conn.execute("SELECT pillar, COUNT(*) as cnt FROM cm_research_candidates WHERE DATE(created_at) = DATE('now') GROUP BY pillar ORDER BY cnt DESC").fetchall()
for r in pillar:
    print(f'  {r[0]}: {r[1]}')

print()
# Top candidates
print('=== Top 5 candidates ===')
top = conn.execute("""
    SELECT id, title, pillar, vibe_score, source_name 
    FROM cm_research_candidates 
    WHERE status = 'approved' AND DATE(created_at) = DATE('now')
    ORDER BY vibe_score DESC 
    LIMIT 5
""").fetchall()
for r in top:
    print(f'  {r[0]}: {r[1][:40]} ({r[2]}) - {r[3]}/10 from {r[4]}')
