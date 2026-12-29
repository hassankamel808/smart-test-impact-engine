"""Validate repeated-run evidence and export paired timing observations."""

import argparse
import csv
import shutil
import statistics
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from audit_docker_exports import M2, ROOT, read_ids, read_reference, require
from validate_snapshot import read_json

sys.path.insert(0, str(M2.parent / "harness"))
from junit_to_records import classify, nodeid_to_key


def junit_outcomes(path, inventory):
    keys = {nodeid_to_key(node): node for node in inventory}
    require(len(keys) == len(inventory), "Ambiguous pytest JUnit keys")
    outcomes = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        key = case.get("classname", ""), case.get("name", "")
        require(key in keys and keys[key] not in outcomes, f"{path}: unexpected or duplicate {key}")
        outcomes[keys[key]] = classify(case)[0]
    require(outcomes.keys() == inventory, f"{path}: inventory mismatch")
    return outcomes


def summarize(source, destination):
    inventory = read_ids(M2 / "inventory/expected_tests.txt")
    expected = {node: record["outcome"] for node, record in read_reference(inventory)[0].items()}
    with (ROOT / "canonical-mode-selected-tests.csv").open(newline="", encoding="utf-8") as stream:
        expected_selection = {row["test_id"] for row in csv.DictReader(stream)
                              if row["selector"] == "coverage-conservative"}
    require(expected_selection and expected_selection <= inventory, "Canonical selection is invalid")
    records = []
    for run in sorted(source.glob("repeat-*")):
        raw = run / "measurement.json"
        if not raw.exists():
            continue
        measurements = read_json(raw)
        selected = read_ids(run / "selected.txt")
        require(len(selected) == measurements["selected_count"] and selected == expected_selection,
                f"{run}: selected IDs differ from the canonical scenario")
        full_outcomes = junit_outcomes(run / "full/junit.xml", inventory)
        require(full_outcomes == expected, f"{run}: full suite differs from M2")
        selected_outcomes = junit_outcomes(run / "selected/junit.xml", selected)
        require(selected_outcomes == {node: expected[node] for node in selected},
                f"{run}: selected outcomes differ from M2")
        result_dir = destination / run.name
        result_dir.mkdir(parents=True, exist_ok=True)
        for relative in ("full/junit.xml", "full/suite.log", "selected/junit.xml", "selected/suite.log",
                         "snapshot/manifest.json", "snapshot/coverage.log", "snapshot/timings.json",
                         "selected.txt", "measurement.json"):
            target = result_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(run / relative, target)
        records.append({"repeat": run.name, **measurements})
    require(records, "No completed measurements")
    with (destination / "paired-timings.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)
    print("| Operation | " + " | ".join(row["repeat"] for row in records) + " | Median | Min–max |")
    print("| --- |" + " ---: |" * (len(records) + 2))
    for key in records[0]:
        if not key.endswith("_s"):
            continue
        values = [row[key] for row in records]
        cells = [f"{value:.3f}" for value in values]
        print(f"| {key} | " + " | ".join(cells)
              + f" | {statistics.median(values):.3f} | {min(values):.3f}–{max(values):.3f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_timing_directory", type=Path)
    parser.add_argument("submission_evidence_directory", type=Path)
    args = parser.parse_args()
    summarize(args.raw_timing_directory, args.submission_evidence_directory)
