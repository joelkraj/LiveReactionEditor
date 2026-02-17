"""Check NULL category candidates"""
import sqlite3
import sys
sys.stdout.reconfigure(encoding='utf-8')

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

# Get count
null_count = cur.execute('''
    SELECT COUNT(*) FROM cm_research_candidates 
    WHERE category IS NULL AND status IN ('briefed', 'approved')
''').fetchone()[0]

print(f'NULL category candidates: {null_count}')

# These are legacy - from before the fix
# New candidates will have proper categories
print(f'Note: These are legacy candidates from before the NULL category fix')
