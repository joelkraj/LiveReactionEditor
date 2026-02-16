import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')

# Show all blacklist entries with 'beast' or 'bart'
entries = conn.execute("SELECT source_url FROM cm_research_blacklist WHERE source_url LIKE '%beast%' OR source_url LIKE '%bart%'").fetchall()
print('=== All Beast + Bart entries ===')
for e in entries:
    print(f'  {e[0]}')
