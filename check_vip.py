import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
conn.row_factory = sqlite3.Row

print('=== VIP Channels ===')
vips = conn.execute('SELECT * FROM cm_vip_source_channels').fetchall()
for v in vips:
    v = dict(v)
    name = v.get("channel_name", "N/A")
    hit_rate = v.get("hit_rate", "N/A")
    total = v.get("total_candidates", 0)
    print(f'  {name}: hit_rate={hit_rate}, total={total}')

print(f'\nTotal VIPs: {len(vips)}')

print('\n=== Blacklist (first 10) ===')
bl = conn.execute('SELECT * FROM cm_research_blacklist').fetchall()
for b in bl[:10]:
    b = dict(b)
    url = b.get("source_url", "")[:60]
    print(f'  {url}')
print(f'\nTotal blacklisted: {len(bl)}')

print('\n=== Source Performance (from feedback) ===')
# Check if we have any feedback data
fb = conn.execute('SELECT COUNT(*) FROM cm_research_feedback').fetchone()
print(f'Feedback records: {fb[0]}')
