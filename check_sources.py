from core.content_manager.db import CMDatabase
db = CMDatabase('C:/Users/Yeyian PC/Videos/ContentBot/lre.db')

# Get source performance (last 30 days)
sources = db.get_source_performance(days_back=30)

print('=== Source Performance (top 15) ===')
for s in sources[:15]:
    hr = s['hit_rate']
    total = s['total_candidates']
    promoted = s['promoted']
    name = s['source_name']
    print(f'  {name}: {hr:.1%} ({total} cand, {promoted} promoted)')
