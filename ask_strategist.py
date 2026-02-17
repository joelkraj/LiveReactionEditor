"""Ask strategist for recommendations"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ['BRAVE_API_KEY'] = 'BSAKRWlCvOnqduvHGi6qOcmUIbdcuvm'

from core.command_center import get_command_center

cc = get_command_center()

print("=== ASKING STRATEGIST ===\n")
response = cc.ask_strategist("Based on current trending topics in gaming and entertainment, what content should we focus on for maximum views? Give me specific content ideas.")
print(response[:2000])
