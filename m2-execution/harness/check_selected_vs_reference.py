#!/usr/bin/env python3
"""Usage: check_selected_vs_reference.py SELECTED_RUN_DIR REFERENCE_RUN_DIR
Prints each selected test's outcome next to the reference (full-suite) outcome. Exit 1 on any difference."""
import json, sys
from pathlib import Path


def load(d):
    lines = (Path(d) / "attempt_records.jsonl").read_text().splitlines()
    return {r["test_id"]: r for r in (json.loads(l) for l in lines if l.strip())}


sel, ref = load(sys.argv[1]), load(sys.argv[2])
bad = 0
for t, r in sel.items():
    o = ref.get(t, {}).get("outcome", "not in reference")
    same = o == r["outcome"]
    bad += not same
    print(f"{'same' if same else 'DIFF':5} {r['outcome']:8} (reference {o:8}) {r['duration_s']}s  {t}")
print(f"{len(sel)} selected tests, {bad} differ from the reference")
sys.exit(1 if bad else 0)