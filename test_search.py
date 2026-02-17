"""Test web search"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ['BRAVE_API_KEY'] = 'BSAKRWlCvOnqduvHGi6qOcmUIbdcuvm'

from core.content_manager.strategist import _do_search_trends

# Test entertainment pillar
print("=== TRENDING IN ENTERTAINMENT ===\n")
result = _do_search_trends(None, '', {'category': 'entertainment'})

if result.get('results'):
    for r in result['results'][:5]:
        print(r['title'])
        desc = r.get('description', '')
        if desc:
            print(f"  {desc[:200]}")
        print()
else:
    print(result)
