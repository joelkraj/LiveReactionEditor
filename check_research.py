import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

# Check research runs
run = conn.execute('SELECT id, status, pillar, candidates_found, quota, error_message FROM cm_research_runs ORDER BY created_at DESC LIMIT 1').fetchone()
if run:
    print('=== Last run ===')
    print(f'ID: {run["id"]}')
    print(f'Status: {run["status"]}')
    print(f'Pillar: {run["pillar"]}')
    print(f'Candidates found: {run["candidates_found"]}')
    print(f'Quota: {run["quota"]}')
    print(f'Error: {run.get("error_message", "none")}')
    print()
    
# Check candidates
count = conn.execute('SELECT COUNT(*) FROM cm_research_candidates').fetchone()
print(f'Total candidates in DB: {count[0]}')

# Check today's candidates
today = conn.execute("SELECT COUNT(*) FROM cm_research_candidates WHERE DATE(created_at) = DATE('now')").fetchone()
print(f'Candidates today: {today[0]}')
