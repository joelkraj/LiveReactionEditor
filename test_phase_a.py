"""Quick smoke test for Phase A: context + action system."""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from core.content_manager.strategist import (
    _extract_action_blocks, _extract_memory_blocks,
    _extract_notify_blocks, _clean_response,
)

# Test 1: Action block extraction
raw = """I'll upload that right now for you.

```action
[{"action": "upload_now", "content_id": "abc123"}]
```

Done! The upload job has been created."""

actions = _extract_action_blocks(raw)
assert len(actions) == 1, f"Expected 1 action, got {len(actions)}"
assert actions[0]["action"] == "upload_now"
assert actions[0]["content_id"] == "abc123"
print("✓ Action block extraction works")

# Test 2: Multiple actions
raw2 = """Scheduling 4 shorts for Channel B.

```action
[
  {"action": "schedule", "content_id": "def1", "account_id": "ch_b", "scheduled_at": "2026-02-13T14:00Z"},
  {"action": "schedule", "content_id": "def2", "account_id": "ch_b", "scheduled_at": "2026-02-13T16:00Z"},
  {"action": "upload_now", "content_id": "abc1"}
]
```
"""
actions2 = _extract_action_blocks(raw2)
assert len(actions2) == 3, f"Expected 3 actions, got {len(actions2)}"
print("✓ Multiple actions extraction works")

# Test 3: Clean response strips all block types
raw3 = """Here's my analysis.

```memory
[{"type": "strategy", "content": "comedy works best"}]
```

And a notification:

```notify
[{"title": "Alert", "message": "Check this", "priority": "high"}]
```

Plus actions:

```action
[{"action": "scan"}]
```

That's all!"""

cleaned = _clean_response(raw3)
assert "```memory" not in cleaned
assert "```notify" not in cleaned
assert "```action" not in cleaned
assert "Here's my analysis" in cleaned
assert "That's all!" in cleaned
print("✓ Clean response strips all block types")

# Test 4: Malformed JSON handled gracefully
raw4 = """Trying this:

```action
[{"action": "upload_now", "content_id": BROKEN}]
```
"""
actions4 = _extract_action_blocks(raw4)
assert len(actions4) == 0, "Malformed JSON should return empty list"
print("✓ Malformed JSON handled gracefully")

# Test 5: No action blocks
raw5 = "Just a regular response with no blocks."
actions5 = _extract_action_blocks(raw5)
assert len(actions5) == 0
print("✓ No blocks returns empty list")

# Test 6: Context builder imports and runs
from core.content_manager.context import build_agent_context, _fmt
assert _fmt(1200) == "1.2K"
assert _fmt(1500000) == "1.5M"
assert _fmt(500) == "500"
print("✓ Context builder helpers work")

# Test 7: Action map lazy load
from core.content_manager.strategist import _get_action_map
action_map = _get_action_map()
expected_actions = [
    "upload_now", "schedule", "reschedule", "reassign",
    "classify", "classify_all", "auto_schedule",
    "scan", "run_cycle", "generate_metadata",
]
for a in expected_actions:
    assert a in action_map, f"Missing action: {a}"
print(f"✓ Action map has all {len(expected_actions)} actions")

print("\n=== All Phase A smoke tests passed! ===")
