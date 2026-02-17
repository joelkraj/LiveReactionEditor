"""Ask strategist for recommendations - detailed"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ['BRAVE_API_KEY'] = 'BSAKRWlCvOnqduvHGi6qOcmUIbdcuvm'

from core.content_manager.strategist import chat
from core.content_manager.db import CMDatabase

db = CMDatabase(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
workspace = r'C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3'

print("=== ASKING STRATEGIST ===\n")

result = chat(db, "What content should we make based on current trends? Give me 3 specific ideas.", workspace_path=workspace)

print("RESPONSE:")
print(result.get('response', 'No response')[:3000])
