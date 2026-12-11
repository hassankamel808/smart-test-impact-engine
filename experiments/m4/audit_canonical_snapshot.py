"""Reconcile the approved-scope coverage export with the M2 reference."""

import argparse
import csv
from collections import Counter
from pathlib import Path

from audit_docker_exports import GAP_REASONS, M2, ROOT, read_coverage, read_ids, read_reference, require
from validate_snapshot import read_json, snapshot_id, validate_snapshot

MODE = "src/black/mode.py"


def audit(snapshot):
    manifest = validate_snapshot(snapshot)
    inventory = read_ids(snapshot / manifest["artifacts"]["test_inventory"]["path"])
    require(inventory == read_ids(snapshot / "collection-only-ids.txt"), "Collection stages disagree")
    require(inventory == read_ids(M2 / "inventory/expected_tests.txt"), "M2 inventory differs")
    footprints = read_coverage(snapshot, "", inventory)
    require(all(path.startswith("src/") or path == "action/main.py"
                for files in footprints.values() for path in files), "Footprint outside approved scope")

    results = read_json(snapshot / "test-results.json")
    require(results["exit_status"] == 0 and set(results["tests"]) == inventory,
            "Canonical pytest phase records are incomplete")
    references = read_reference(inventory)
    outcomes = Counter()
    audit_rows = []
    direct, fallback = set(), set()
    for node in sorted(inventory):
        phases = set(results["tests"][node].values())
        require(phases and phases <= {"passed", "skipped"}, f"Unexpected phase result for {node}")
        outcome = "skipped" if "skipped" in phases else "passed"
        require(all(run[node]["outcome"] == outcome for run in references), f"M2 outcome differs for {node}")
        require(all(run[node]["commit_sha"] == manifest["commit_sha"]
                    and run[node]["image_id"] == manifest["environment"]["docker"]["digest"]
                    for run in references), f"M2 provenance differs for {node}")
        outcomes[outcome] += 1
        paths = footprints[node]
        reason = GAP_REASONS.get(node, "")
        if not paths and not reason:
            reason = "skipped in M2 phase" if outcome == "skipped" else "no recorded in-scope lines"
        if reason:
            fallback.add(node)
        if MODE in paths:
            direct.add(node)
        audit_rows.append((node, outcome, "mapped" if paths else "missing", "|".join(sorted(paths)), reason))

    require(direct, f"Missing coverage for {MODE}")
    identifier = snapshot_id(manifest)
    with (ROOT / "canonical-mapping-status.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["snapshot_id", "test_id", "outcome", "mapping_status", "covered_files", "fallback_reason"])
        writer.writerows((identifier, *row) for row in audit_rows)
    with (ROOT / "canonical-mode-selected-tests.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["snapshot_id", "changed_file", "selector", "test_id", "reason"])
        for selector, ids in (("coverage-only", direct), ("coverage-conservative", direct | fallback)):
            for node in sorted(ids):
                reason = "direct file hit" if node in direct else GAP_REASONS.get(node, "missing footprint")
                writer.writerow((identifier, MODE, selector, node, reason))
    return {
        "snapshot_id": identifier,
        "tests": len(inventory),
        "outcomes": dict(outcomes),
        "mapped": sum(bool(paths) for paths in footprints.values()),
        "measured_files": len(set().union(*footprints.values())),
        "direct_hits": len(direct),
        "mandatory_fallback": len(fallback),
        "overlap": len(direct & fallback),
        "conservative_selection": len(direct | fallback),
    }


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?", default=ROOT / "canonical-coverage-snapshot")
    args = parser.parse_args()
    print(json.dumps(audit(args.snapshot), indent=2))
