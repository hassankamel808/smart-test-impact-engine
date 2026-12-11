"""Build the M4 -> Stage D handoff: fix/parent SHAs and per-revision baseline selections.

Usage: python build_stage_d_handoff.py PATH_TO_BLACK_CLONE

Path and Coverage.py selections use the canonical snapshot at the pinned commit
0aa7ce69 and its 796-node inventory. They are a qualified pilot, not parent-revision
results: see stage-d-handoff/README.md.
"""

import argparse
import csv
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage-d-handoff"
SNAPSHOT = ROOT / "canonical-coverage-snapshot"
MAPPING = ROOT / "canonical-mapping-status.csv"

# (fix_id, upstream PR, fix/head SHA). Parents are read from git, not hard-coded.
FIXES = (
    ("fix-5687", 5687, "0aa7ce6926f097d06e348edf89937d3f770b37f1"),
    ("fix-5619", 5619, "e6928088181fb55872fa9013383a4834002c20bf"),
    ("fix-5666", 5666, "4799e3405c070545855722647cbc965eb527b41e"),
    ("fix-5683", 5683, "cf3e0938971fc5cd0d71e7b696e86a6fb953332a"),
    ("fix-5686", 5686, "0b5c7a41467e4090a366afc4c2bae701e6ede31e"),
)


def git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def in_scope(path):
    return (path.startswith("src/") and path.endswith(".py")) or path == "action/main.py"


def load_mapping():
    with MAPPING.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    snapshot_ids = {row["snapshot_id"] for row in rows}
    assert len(snapshot_ids) == 1, "mapping must come from one snapshot"
    return snapshot_ids.pop(), rows


def path_selection(production, inventory):
    """Frozen rule: tests/test_<stem>.py; full suite if any changed file lacks a module."""
    if not production:
        return set(inventory), "empty change list: full suite"
    modules = {node.split("::", 1)[0] for node in inventory}
    selected = set()
    for path in production:
        module = f"tests/test_{Path(path).stem}.py"
        if module not in modules:
            return set(inventory), f"no collected {module}: full suite"
        selected |= {node for node in inventory if node.startswith(module + "::")}
    return selected, "matching test module"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("black_clone", type=Path)
    args = parser.parse_args()

    manifest = json.loads((SNAPSHOT / "manifest.json").read_text(encoding="utf-8"))
    snapshot_commit = manifest["commit_sha"]
    snapshot_date = git(args.black_clone, "show", "-s", "--format=%cI", snapshot_commit)
    snapshot_id, mapping = load_mapping()
    inventory = sorted(row["test_id"] for row in mapping)
    footprint = {row["test_id"]: set(filter(None, row["covered_files"].split("|"))) for row in mapping}
    fallback = {row["test_id"]: row["fallback_reason"] for row in mapping if row["fallback_reason"]}
    OUT.mkdir(exist_ok=True)

    fix_rows, path_rows, cov_rows, summary = [], [], [], []
    for fix_id, pr, head in FIXES:
        parents = git(args.black_clone, "show", "-s", "--format=%P", head).split()
        assert len(parents) == 1, f"{head} is a merge commit"
        base = parents[0]
        subject = git(args.black_clone, "show", "-s", "--format=%s", head)
        head_date = git(args.black_clone, "show", "-s", "--format=%cI", head)
        base_date = git(args.black_clone, "show", "-s", "--format=%cI", base)
        changed = git(args.black_clone, "diff", "--name-only", base, head).splitlines()
        production = sorted(p for p in changed if in_scope(p))
        tests = sorted(p for p in changed if p.startswith("tests/"))
        other = sorted(set(changed) - set(production) - set(tests))
        fix_rows.append([fix_id, pr, subject, base, head, base_date, head_date,
                         "|".join(production), "|".join(tests), "|".join(other)])

        # Snapshot commit relative to the base: same, ancestor (older), or later (future data).
        if snapshot_commit == base:
            relation = "parent revision"
        elif subprocess.run(["git", "-C", str(args.black_clone), "merge-base", "--is-ancestor",
                             snapshot_commit, base]).returncode == 0:
            relation = "older than parent"
        else:
            relation = "later than parent (future data)"

        keys = [base, head, fix_id, snapshot_id, snapshot_commit]
        selected, reason = path_selection(production, inventory)
        path_rows += [[*keys, "path", node, reason] for node in sorted(selected)]
        summary.append([*keys, relation, "path", len(inventory), len(selected), reason])

        direct = {node for node in inventory if footprint[node] & set(production)}
        for selector, ids in (("coverage-only", direct), ("coverage-conservative", direct | set(fallback))):
            for node in sorted(ids):
                why = "direct file hit" if node in direct else f"mandatory fallback: {fallback[node]}"
                cov_rows.append([*keys, selector, node, why])
            summary.append([*keys, relation, selector, len(inventory), len(ids), ""])
        summary.append([*keys, relation, "testmon", len(inventory), "", "not run: needs Docker"])

    selection_header = ["base_sha", "head_sha", "fix_id", "snapshot_id", "snapshot_commit",
                        "selector", "test_id", "reason"]
    for name, header, rows in (
        ("fix_shas.csv", ["fix_id", "upstream_pr", "subject", "parent_sha", "fix_sha", "parent_date",
                          "fix_date", "production_files", "test_files", "other_files"], fix_rows),
        ("selected-tests-path.csv", selection_header, path_rows),
        ("selected-tests-coveragepy.csv", selection_header, cov_rows),
        ("selection-summary.csv", ["base_sha", "head_sha", "fix_id", "snapshot_id", "snapshot_commit",
                                   "snapshot_vs_parent", "selector", "inventory_count", "selected_count",
                                   "note"], summary),
    ):
        with (OUT / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)

    config = manifest["configuration"]
    provenance = {
        "snapshot_id": snapshot_id,
        "repository": manifest.get("repository", "psf/black"),
        "commit_sha": snapshot_commit,
        "commit_date": snapshot_date,
        "collected_at": manifest["collected_at"],
        "image": "black-ref:0aa7ce6",
        "image_id": manifest["environment"]["docker"]["digest"],
        "environment": {k: manifest["environment"][k] for k in
                        ("os", "architecture", "python_version", "pytest_version", "coverage_version")},
        "pytest_cov": None,
        "scope": {
            "method": "Coverage.py API inside a pytest plugin (no pytest-cov, so neither --cov=black nor --cov=src)",
            "coverage_source_option": ["src", "action"],
            "approved_scope_after_filter": list(config["production_scope"]),
            "equivalent_cli": "closest to --cov=src plus action/main.py; wider than --cov=black "
                              "(adds src/blackd, src/blib2to3, action/main.py)",
            "coverage_engine": config["coverage_engine"],
        },
        "commands": {
            "host": "bash experiments/m4/run_snapshot.sh OUTPUT_DIR",
            "collection": config["collection_command"],
            "coverage": config["coverage_command"],
        },
        "environment_variables": config["environment_variables"],
        "optional_dependencies": config["optional_dependencies"],
        "inventory_size": len(inventory),
        "manifest": "experiments/m4/canonical-coverage-snapshot/manifest.json",
        "environment_manifest": "experiments/m4/canonical-environment-manifest.json",
    }
    (OUT / "snapshot-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    for row in summary:
        print(row[2], row[5], row[6], row[8], row[9])


if __name__ == "__main__":
    main()
