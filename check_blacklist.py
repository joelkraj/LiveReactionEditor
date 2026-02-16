import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Check if Ludwig is already blacklisted
bl = conn.execute("SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE '%Ludwig%'").fetchall()
print('=== Blacklist for Ludwig ===')
print(f'Count: {len(bl)}')
for b in bl[:5]:
    print(f'  {b[0]}')

# Check Joe Bart
jb = conn.execute("SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE '%JoeBart%' OR source_url LIKE '%Joe Bart%'").fetchall()
print('\n=== Blacklist for Joe Bart ===')
print(f'Count: {len(jb)}')

# MrBeast channels
mb = conn.execute("SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE '%MrBeast%'").fetchall()
print('\n=== Blacklist for MrBeast ===')
print(f'Count: {len(mb)}')

# What should be blacklisted (from candidate sources with 0% hit rate)
print('\n=== Sources to blacklist ===')
sources_to_block = [
    'Ludwig',
    'Joe Bart Games',
    'Joe Bart VODs',
    'Joe Bart Clips',
    'MrBeast',
    'MrBeast Gaming',
    'MrBeast 2',
    'MrBeast and Beast Philanthropy',
    'Beast Reacts',
    'Beast Animations',
]
for s in sources_to_block:
    print(f'  {s}')
