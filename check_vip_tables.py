import sqlite3

conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

# Check tables
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cur.fetchall()
print('Tables:')
for t in tables:
    print(f' - {t[0]}')

# Check if vip_channels exists in any table
print('\nLooking for VIP-related tables...')
for t in tables:
    if 'vip' in t[0].lower():
        print(f'Found: {t[0]}')
