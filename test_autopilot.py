"""Test Autopilot"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from core.autopilot import get_autopilot

ap = get_autopilot()

print("=== SYSTEM STATUS ===")
status = ap.status()
for k, v in status.items():
    print(f"  {k}: {v}")

print("\n=== TODOS ===")
todos = ap.get_things_to_do()
if todos:
    for t in todos:
        print(f"  [{t['priority']}] {t['action']} - {t['reason']}")
else:
    print("  All clear!")

print("\n=== TEST COMMAND ===")
result = ap.execute_command("status")
print(result)
