"""
Categorize unresolved calls in saved impact reports (review H4).

    python scripts/summarize_unresolved.py RUN_DIR > summary.md
"""
import json
import sys
from collections import Counter
from pathlib import Path


def shape(item):
    call = item["call"]

    if item["category"] == "internal_unresolved" and "." in call and (
        ")." in call
    ):
        return "method on an expression result, e.g. Path(x).resolve"

    return item["reason"]


def main(run_dir):
    print("# Unresolved calls in saved impact reports\n")

    for path in sorted(Path(run_dir).glob("*/impact_report.json")):
        calls = json.loads(path.read_text("utf-8"))["unresolved_calls"]
        counts = Counter((c["category"], shape(c)) for c in calls)
        tests = sum(c["file"].startswith("tests/") for c in calls)

        print(f"## {path.parent.name}\n")
        print(f"{len(calls)} records, {tests} of them inside tests/.\n")
        print("| Category | Shape | Count |\n|---|---|---|")

        for (category, reason), count in counts.most_common():
            print(f"| {category} | {reason} | {count} |")

        print()


if __name__ == "__main__":
    main(sys.argv[1])
