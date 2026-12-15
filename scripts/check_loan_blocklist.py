"""Validate src/shield/apps/loan_blocklist.json after adding rows (D50). Prints the problems and exits 1, or a one-line summary.

    python3 scripts/check_loan_blocklist.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from shield.apps import loan_blocklist as lb

data = json.loads(lb.PATH.read_text())
bad = lb.validate(data)
if bad:
    print("\n".join(bad)); sys.exit(1)
entries = data["entries"]
print(f"OK: {sum(e['match'] == 'package' for e in entries)} package entries, {sum(e['match'] == 'name' for e in entries)} name entries, "
      f"reviewed {data['reviewed']}{' (STALE: re-review)' if lb.stale(data['reviewed']) else ''}")
