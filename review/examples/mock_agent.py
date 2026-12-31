"""Offline fixture for the pricing example only."""
import json
import sys

prompt = sys.stdin.buffer.read().decode()
if "+    return total > 100" not in prompt or "evidencegate-review" not in prompt:
    sys.exit(1)

print(json.dumps({
    "status": "completed",
    "requires_human_review": False,
    "findings": [{
        "id": "F1",
        "file": "pricing.py",
        "line": 3,
        "type": "boundary",
        "severity": "medium",
        "evidence": "The new > comparison excludes orders of exactly 100 despite the inclusive contract.",
        "suggested_validation": "Assert free_shipping(99), (100), (101) return False, True, True respectively."
    }]
}))
