"""Single source of truth for per-test footprints and mandatory fallback membership.

Every M4 consumer (canonical audit, timing runner, file-level and function-level selectors,
revision pipeline) derives fallback membership through `mapping_rows`, or reads the
mapping-status CSV that `write_mapping` produced from it. Nothing else may define the set.

A test is in mandatory fallback when its coverage cannot be trusted:
- it is listed in KNOWN_UNTRUSTED (subprocess, platform branch, docs or optional-config
  check), even if an incidental line was recorded, or
- for projects other than Black, collection recorded a reason (it started another process, or uses a
  shared fixture that ran production code), or
- it has no recorded in-scope lines (reason: skipped, or no recorded in-scope lines).
"""

import csv
import json
from pathlib import Path

from audit_docker_exports import GAP_REASONS, read_coverage, read_ids, require

KNOWN_UNTRUSTED = dict(GAP_REASONS)
HEADER = ["snapshot_id", "test_id", "outcome", "mapping_status", "covered_files", "fallback_reason"]


def phase_outcome(phases):
    """Collapse pytest phase records to one outcome."""
    if "failed" in phases or "error" in phases:
        return "failed"
    return "skipped" if "skipped" in phases else "passed"


def fallback_reason(test_id, footprint, outcome):
    reason = KNOWN_UNTRUSTED.get(test_id, "")
    if not footprint and not reason:
        reason = "skipped in M2 phase" if outcome == "skipped" else "no recorded in-scope lines"
    return reason


def recorded_gaps(snapshot):
    """{test: reason} found while collecting (project_coverage.py); None for Black, whose list is above."""
    path = Path(snapshot) / "coverage-gaps.json"
    return json.loads(path.read_text(encoding="utf-8"))["untrusted_tests"] if path.exists() else None


def mapping_rows(snapshot, manifest):
    """Return one row per inventory test: test_id, outcome, mapping_status, covered_files, fallback_reason."""
    inventory = read_ids(snapshot / manifest["artifacts"]["test_inventory"]["path"])
    footprints = read_coverage(snapshot, "", inventory)
    results = json.loads((snapshot / "test-results.json").read_text(encoding="utf-8"))
    require(set(results["tests"]) == inventory, f"Phase records do not cover the inventory in {snapshot}")
    gaps = recorded_gaps(snapshot)
    rows = []
    for node in sorted(inventory):
        outcome = phase_outcome(set(results["tests"][node].values()))
        paths = footprints[node]
        rows.append({
            "test_id": node,
            "outcome": outcome,
            "mapping_status": "mapped" if paths else "missing",
            "covered_files": "|".join(sorted(paths)),
            "fallback_reason": fallback_reason(node, paths, outcome) if gaps is None
            else gaps.get(node) or ("" if paths else "skipped at base" if outcome == "skipped"
                                    else "no recorded in-scope lines"),
        })
    return rows


def write_mapping(rows, snapshot_id, path):
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows([snapshot_id, *(row[key] for key in HEADER[1:])] for row in rows)


def load_mapping(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    ids = {row["snapshot_id"] for row in rows}
    require(len(ids) == 1, f"{path} must come from exactly one snapshot")
    return ids.pop(), rows


def fallback_set(rows):
    """test_id -> reason for every mandatory fallback test."""
    return {row["test_id"]: row["fallback_reason"] for row in rows if row["fallback_reason"]}


def footprints(rows):
    return {row["test_id"]: set(filter(None, row["covered_files"].split("|"))) for row in rows}
