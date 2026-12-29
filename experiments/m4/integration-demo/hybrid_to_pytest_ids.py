"""Resolve M3 Hybrid test IDs to real pytest node IDs for the execution layer.

M3's hybrid_selector.py normalises IDs to a module form (tests/test_x.py::a -> tests.test_x::a)
and its final output keeps only that form. pytest cannot run it as is. This resolves each Hybrid ID
against the head revision's collect-only inventory, using the same normalisation as M3:

  exact     normalise(inventory ID) == Hybrid ID
  function  the Hybrid ID names a parametrised function: every inventory ID "Hybrid ID[...]"
  unresolved  neither; reported, never guessed

Usage: python hybrid_to_pytest_ids.py HYBRID_RESULTS INVENTORY --out NODE_IDS --report REPORT
This is an M4-side adapter for the demonstration. It doesn't change M3's code or output.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path


def normalize_test_id(test_id):
    """Same rule as normalize_test_id in M3's src/hybrid_selector.py (commit 129012a)."""
    test_id = str(test_id).replace("\\", "/").strip()
    if "::" not in test_id:
        return test_id
    test_file, test_name = test_id.split("::", 1)
    parts = test_file.split("/")
    if "tests" in parts:
        test_file = "/".join(parts[parts.index("tests"):])
    test_file = test_file.replace("/", ".")
    if test_file.endswith(".py"):
        test_file = test_file[:-3]
    return f"{test_file}::{test_name}"


def resolve(hybrid_ids, inventory):
    by_normalized = defaultdict(list)
    for node in inventory:
        by_normalized[normalize_test_id(node)].append(node)
    resolved, rows = [], []
    for hid in hybrid_ids:
        nodes, how = by_normalized.get(hid, []), "exact"
        if not nodes:
            nodes = [n for n in inventory if normalize_test_id(n).startswith(hid + "[")]
            how = "function" if nodes else "unresolved"
        row = {"hybrid_id": hid, "resolution": how, "node_ids": nodes}
        if how == "unresolved":
            name = hid.split("::", 1)[1] if "::" in hid else hid
            dotted = hid.split("::", 1)[0] + "::" + name.replace(".", "::") if "." in name.split("[")[0] else None
            if dotted and (by_normalized.get(dotted) or any(normalize_test_id(n).startswith(dotted + "[") for n in inventory)):
                row["cause"] = "class method written as Class.method; pytest uses Class::method"
                row["would_resolve_as"] = dotted
            else:
                row["cause"] = "no such test in the head revision's inventory"
        rows.append(row)
        resolved.extend(nodes)
    return list(dict.fromkeys(resolved)), rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("hybrid_results", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    hybrid = json.loads(args.hybrid_results.read_text(encoding="utf-8"))
    inventory = [line.strip() for line in args.inventory.read_text(encoding="utf-8").splitlines() if line.strip()]
    hybrid_ids = [t["test_id"] for t in hybrid["selected_tests"]]
    nodes, rows = resolve(hybrid_ids, inventory)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(n + "\n" for n in nodes), encoding="utf-8")
    counts = defaultdict(int)
    for row in rows:
        counts[row["resolution"]] += 1
    paths = defaultdict(int)
    for t in hybrid["selected_tests"]:
        f = str(t.get("test_file") or "")
        kind = ("windows-absolute" if len(f) > 2 and f[1] == ":" else
                "posix-absolute" if f.startswith("/") else
                "repository-relative" if f.startswith("tests/") else "other")
        paths[kind] += 1
    report = {
        "hybrid_results": str(args.hybrid_results.name),
        "hybrid_ids": len(hybrid_ids),
        "resolution_counts": dict(counts),
        "pytest_node_ids": len(nodes),
        "test_file_forms_in_hybrid_output": dict(paths),
        "unresolved": [r["hybrid_id"] for r in rows if r["resolution"] == "unresolved"],
        "unresolved_causes": {r["hybrid_id"]: r["cause"] for r in rows if r["resolution"] == "unresolved"},
        "rows": rows,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
