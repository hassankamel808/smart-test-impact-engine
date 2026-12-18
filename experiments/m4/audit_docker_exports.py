"""Recompute diagnostic selections and join retained M2 and M4 evidence."""

import csv
import json
from collections import defaultdict
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
M2 = ROOT.parent.parent / "m2-execution" / "artifacts"
NARROW = ROOT / "runs/coverage-004"
EXPANDED = ROOT / "runs/coverage-005"
FILES = ("mode.py", "ranges.py", "trans.py", "nodes.py")
REFERENCE_RUNS = ("run-007", "run-008", "run-009")
GAP_REASONS = {
    "tests/test_black.py::test_docstring_with_custom_doctest_option": "subprocess coverage missing",
    "tests/test_black.py::BlackTestCase::test_find_pyproject_toml_no_common_parent": "Windows branch",
    "tests/test_black.py::BlackTestCase::test_find_user_pyproject_toml_windows": "Windows branch",
    "tests/test_black.py::BlackTestCase::test_normalize_path_ignore_windows_junctions_outside_of_root": "Windows branch",
    "tests/test_blackd.py::test_blackd_startup_on_windows_with_many_cpus": "Windows subprocess branch",
    "tests/test_docs.py::test_feature_lists_are_up_to_date": "documentation check",
    "tests/test_no_ipynb.py::test_ipynb_diff_with_no_change_single": "optional configuration path",
    "tests/test_no_ipynb.py::test_ipynb_diff_with_no_change_dir": "optional configuration path",
}
EXPANDED_GAP_REASONS = {
    **GAP_REASONS,
    "tests/test_tokenize.py::test_simple": "src/blib2to3 outside measured scope",
    "tests/test_tokenize.py::test_fstring": "src/blib2to3 outside measured scope",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_ids(path):
    ids = path.read_text(encoding="utf-8-sig").splitlines()
    require(ids and "" not in ids and len(ids) == len(set(ids)), f"Invalid IDs in {path}")
    return set(ids)


def read_coverage(directory, suffix, inventory):
    footprints = {}
    with (directory / f"coverage-matrix{suffix}.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            node = row.pop("test_id")
            require(node not in footprints, f"Duplicate matrix row: {node}")
            require(set(row.values()) <= {"0", "1"}, f"Invalid matrix row: {node}")
            footprints[node] = {path for path, hit in row.items() if hit == "1"}

    require(set(footprints) == inventory, f"Matrix IDs differ in {directory}")
    observed = defaultdict(set)
    with (directory / f"per-test-line-coverage{suffix}.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            require(int(row["line_number"]) > 0, "Nonpositive coverage line")
            observed[row["test_id"]].add(row["source_file"])
    require(set(observed) <= inventory, f"Line export has unknown IDs in {directory}")
    require(all(footprints[node] == observed[node] for node in inventory),
            f"Matrix and line export disagree in {directory}")
    return footprints


def path_selection(changed, inventory):
    modules = {f"tests/test_{PurePosixPath(path).stem}.py" for path in changed}
    found = {node for node in inventory if node.split("::", 1)[0] in modules}
    if not modules or {node.split("::", 1)[0] for node in found} != modules:
        return inventory, "missing matching test module or change list"
    return found, ""


def write_csv(name, header, rows):
    with (ROOT / name).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def read_reference(inventory):
    references = []
    for run in REFERENCE_RUNS:
        records = {}
        path = M2 / run / "attempt_records.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            node = record["test_id"]
            require(node not in records, f"Duplicate M2 node in {run}: {node}")
            records[node] = record
        require(set(records) == inventory, f"M2 inventory mismatch in {run}")
        references.append(records)
    return references


def main():
    inventory = read_ids(ROOT / "canonical-collected-tests.txt")
    for path in (M2 / "inventory/expected_tests.txt", NARROW / "collected-test-ids.txt",
                 EXPANDED / "collected-test-ids.txt"):
        require(read_ids(path) == inventory, f"Inventory mismatch: {path}")
    narrow = read_coverage(NARROW / "exports", "", inventory)
    expanded = read_coverage(EXPANDED / "exports", "-expanded", inventory)
    references = read_reference(inventory)
    identity = {(record["commit_sha"], record["image_id"]) for run in references for record in run.values()}
    require(len(identity) == 1, "M2 reference environments differ")
    (commit, image), = identity
    coverage_results = json.loads((NARROW / "test-results.json").read_text(encoding="utf-8"))
    phases = coverage_results["tests"]
    require(coverage_results["exit_status"] == 0 and set(phases) == inventory,
            "Archived coverage phase results do not reconcile")
    for node in inventory:
        outcomes = set(phases[node].values())
        require(outcomes and outcomes <= {"passed", "skipped"}, f"Unexpected coverage outcome: {node}")
        outcome = "skipped" if "skipped" in outcomes else "passed"
        require(all(run[node]["outcome"] == outcome for run in references),
                f"M2 and coverage-004 outcomes differ: {node}")

    # Linux platform-only exits and a known subprocess test remain conservative fallbacks
    # even if harness code incidentally recorded a source line.
    fallback = {node for node, paths in narrow.items() if not paths} | set(EXPANDED_GAP_REASONS)
    require(fallback <= inventory, "Archived diagnostics contain unknown test IDs")
    require({node for node, paths in expanded.items() if not paths} == set(EXPANDED_GAP_REASONS),
            "Expanded diagnostics no longer match the recorded gaps")

    selected_rows, summary_rows = [], []
    for name in FILES:
        changed = f"src/black/{name}"
        direct = {node for node, paths in narrow.items() if changed in paths}
        path_ids, path_fallback = path_selection((changed,), inventory)
        selections = {
            "path": (path_ids, path_fallback),
            "coverage-only": (direct, ""),
            "coverage-conservative": (direct | fallback, "absent or untrusted footprint"),
        }
        for selector, (selected, reason) in selections.items():
            for node in sorted(selected):
                node_reason = ""
                if selector == "path":
                    node_reason = path_fallback or "matching test module"
                elif selector == "coverage-conservative" and node in fallback:
                    node_reason = EXPANDED_GAP_REASONS.get(node, "no src/black footprint")
                    if node in direct:
                        node_reason = "direct coverage plus fallback: " + node_reason
                else:
                    node_reason = "direct file coverage"
                selected_rows.append((commit, "", changed, selector, node, node_reason))
            summary_rows.append((commit, "", changed, selector, len(inventory), len(selected),
                                 f"{1 - len(selected) / len(inventory):.6f}", "", "", reason, "diagnostic"))
        summary_rows.append((commit, "", changed, "testmon", len(inventory), "", "", "", "", "", "not run"))
    write_csv("baseline-selected-tests.csv",
              ("base_sha", "head_sha", "changed_file_scenario", "selector", "test_id", "reason"), selected_rows)
    write_csv("baseline-comparison.csv",
              ("base_sha", "head_sha", "changed_file_scenario", "selector", "inventory_count",
               "selected_count", "reduction_fraction", "fault_recall", "misses", "fallback", "status"), summary_rows)

    rows = []
    for node in sorted(inventory):
        records = [run[node] for run in references]
        outcomes = [record["outcome"] for record in records]
        durations = [record["duration_s"] for record in records]
        reason = EXPANDED_GAP_REASONS.get(node, "no src/black footprint" if node in fallback else "")
        status = ("known gap" if node in EXPANDED_GAP_REASONS else "mapped in src/black" if narrow[node]
                  else "mapped in expanded pilot only")
        rows.append((commit, image, "full (M2 pinned inventory)", node, *outcomes, *durations,
                     len(set(outcomes)) == 1, status, ";".join(sorted(narrow[node])),
                     ";".join(sorted(expanded[node])), reason,
                     # Single-revision inventory (0aa7ce69). Labels belong to (revision, test) pairs and
                     # come from M5's long table, keyed by revision_id + test_id, once approved.
                     "not_labelled", "none yet; see M5 m5_labels_pilot.csv (revision_id + test_id)"))
    write_csv("shared-data-inventory.csv",
              ("revision_sha", "image_id", "test_phase", "test_id",
               "outcome_v3_1", "outcome_v3_2", "outcome_v3_3",
               "duration_s_v3_1", "duration_s_v3_2", "duration_s_v3_3",
               "stable_in_m2_repeats", "mapping_status", "src_black_files", "expanded_pilot_files",
               "diagnostic_fallback_reason", "fault_revealing_label", "label_provenance"), rows)


if __name__ == "__main__":
    main()
