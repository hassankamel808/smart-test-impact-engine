"""Shared readers for M2 and M4 evidence files, and the reviewed list of untrusted Black tests."""

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
M2 = ROOT.parent.parent / "m2-execution" / "artifacts"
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
