"""System Audit Script - LRE v3"""
import sqlite3

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

print('=== DATABASE AUDIT ===')
print()

# Tables
cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
tables = [t[0] for t in cur.fetchall()]
print(f'Tables ({len(tables)}): {tables}')
print()

# Content counts
print('--- Content Counts ---')
for ct in ['longform', 'short']:
    count = cur.execute('SELECT COUNT(*) FROM cm_content WHERE type = ?', (ct,)).fetchone()[0]
    print(f'  {ct}: {count}')

# Content status
print()
print('--- Content Status ---')
for status in ['draft', 'recording', 'recorded', 'editing', 'uploaded', 'published']:
    count = cur.execute('SELECT COUNT(*) FROM cm_content WHERE status = ?', (status,)).fetchone()[0]
    print(f'  {status}: {count}')

# Candidates by status
print()
print('--- Research Candidates ---')
for status in ['briefed', 'approved', 'recorded', 'uploaded', 'rejected', 'pending']:
    count = cur.execute('SELECT COUNT(*) FROM cm_research_candidates WHERE status = ?', (status,)).fetchone()[0]
    print(f'  {status}: {count}')

# Research runs
print()
print('--- Research Runs ---')
total_runs = cur.execute('SELECT COUNT(*) FROM cm_research_runs').fetchone()[0]
print(f'  Total runs: {total_runs}')

# VIP channels
print()
print('--- VIP Channels ---')
vip_count = cur.execute('SELECT COUNT(*) FROM cm_vip_source_channels').fetchone()[0]
print(f'  Total: {vip_count}')

# Source mappings
print()
print('--- Source Mappings ---')
mapping_count = cur.execute('SELECT COUNT(*) FROM cm_source_mappings').fetchone()[0]
print(f'  Total: {mapping_count}')

# Accounts
print()
print('--- Accounts ---')
accounts = cur.execute('SELECT id, account_name, account_type FROM cm_accounts').fetchall()
for a in accounts:
    print(f'  {a[1]} ({a[2]})')

# Upload jobs
print()
print('--- Upload Jobs ---')
for status in ['pending', 'uploading', 'completed', 'failed']:
    count = cur.execute('SELECT COUNT(*) FROM cm_upload_jobs WHERE status = ?', (status,)).fetchone()[0]
    print(f'  {status}: {count}')

# Research feedback
print()
print('--- Research Feedback ---')
feedback_count = cur.execute('SELECT COUNT(*) FROM cm_research_feedback').fetchone()[0]
print(f'  Total feedback: {feedback_count}')

# Blacklist
print()
print('--- Blacklist ---')
bl_count = cur.execute('SELECT COUNT(*) FROM cm_research_blacklist').fetchone()[0]
print(f'  Total entries: {bl_count}')

conn.close()
