"""Hand one fix's M4 selection to M3's Hybrid selector without changing M3's code.

M3's src/hybrid_selector.py reads M4 results from <M3 checkout>/src/output/m4_results.json and
compares base_commit/head_commit with its static output; a mismatch makes it select the full suite.

Usage:
  python export_for_hybrid.py FIX_ID M3_CHECKOUT [--force]

Writes <M3_CHECKOUT>/src/output/m4_results.json (the agreed Hybrid JSON, byte-for-byte the same
content as dynamic-selection/<FIX_ID>.json) and <M3_CHECKOUT>/src/output/m4_provenance.json, then
prints the resolved base and head SHAs. Run M3's static analysis for exactly those SHAs.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SELECTIONS = ROOT / "dynamic-selection"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fix_id")
    parser.add_argument("m3_checkout", type=Path)
    parser.add_argument("--force", action="store_true", help="overwrite an existing m4_results.json")
    args = parser.parse_args()

    source = SELECTIONS / f"{args.fix_id}.json"
    provenance = SELECTIONS / f"{args.fix_id}.provenance.json"
    if not source.exists():
        sys.exit(f"No selection for {args.fix_id} in {SELECTIONS}")
    check = subprocess.run([sys.executable, str(ROOT / "validate_dynamic_selection.py")], capture_output=True, text=True)
    if check.returncode:
        sys.exit("dynamic-selection outputs failed validation:\n" + check.stdout)

    output = args.m3_checkout / "src" / "output"
    if not (args.m3_checkout / "src" / "hybrid_selector.py").exists():
        sys.exit(f"{args.m3_checkout} does not look like an M3 checkout (src/hybrid_selector.py missing)")
    target = output / "m4_results.json"
    if target.exists() and not args.force:
        sys.exit(f"{target} exists; pass --force to replace it")
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    shutil.copyfile(provenance, output / "m4_provenance.json")

    result = json.loads(source.read_text(encoding="utf-8"))
    print(json.dumps({
        "fix_id": args.fix_id,
        "written": str(target),
        "base_commit": result["base_commit"],
        "head_commit": result["head_commit"],
        "selection_status": result["selection_status"],
        "selected_tests_count": result["selected_tests_count"],
        "next_step": "run M3's static analysis for exactly these base and head SHAs, then src/hybrid_selector.py",
    }, indent=2))


if __name__ == "__main__":
    main()
