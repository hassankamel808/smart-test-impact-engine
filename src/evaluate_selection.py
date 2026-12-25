#!/usr/bin/env python3
"""
Smart Test Impact Engine - M3 selector evidence for M5 evaluation.

    python -m src.evaluate_selection --experiment-dir experiments/m3/evaluation/RUN_ID

Reads every fix-*/arm_*/hybrid_results.json and writes evaluation_report.json
and evaluation_summary.csv. Node IDs are compared exactly as written.

Two different recalls are reported and never mixed:

* proxy recall: against tests named by path_test_map.json. This is a
  diagnostic reference, not ground truth.
* fault-revealing recall: against labels passed with --labels. It is official
  only when the label file names who approved it (M5).

M5 owns the final metrics. The input formats below are M3 drafts that still
need agreement with M2 and M5.

--labels FILE
    {"approved_by": "name or null",
     "labels": [{"base_commit": "...", "head_commit": "...",
                 "test_id": "..."}]}

--execution-dir DIR (any number of *.json records from M2)
    {"base_commit": "...", "head_commit": "...", "arm_id": "D",
     "executed_test_ids": ["..."]}
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ARMS = ("A", "B", "C", "D")


def load_json(path):
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"Missing input file: {path}")

    try:
        with path.open("r", encoding="utf-8-sig") as file:
            return json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error


def unique_ids(ids, source):
    """Return the IDs as a set; duplicates and non-node-IDs are errors."""

    ids = list(ids)
    duplicates = sorted(i for i, n in Counter(ids).items() if n > 1)

    if duplicates:
        raise ValueError(f"{source}: duplicate test IDs: {duplicates[:5]}")

    bad = [i for i in ids if not isinstance(i, str) or "::" not in i]

    if bad:
        raise ValueError(f"{source}: not pytest node IDs: {bad[:5]}")

    return set(ids)


def revision(data, source):
    base, head = data.get("base_commit"), data.get("head_commit")

    for value in (base, head):
        if not isinstance(value, str) or len(value) != 40:
            raise ValueError(f"{source}: full 40-character SHAs are required.")

    return base, head


def percent(part, whole):
    return round(part * 100.0 / whole, 2) if whole else None


def find_fix_dirs(experiment_dir):
    """Accept a run directory or a single fix directory."""

    experiment_dir = Path(experiment_dir)

    if any(experiment_dir.glob("arm_*/hybrid_results.json")):
        return [experiment_dir]

    found = sorted({
        path.parent.parent
        for path in experiment_dir.glob("*/arm_*/hybrid_results.json")
    })

    if not found:
        raise FileNotFoundError(
            f"No arm_*/hybrid_results.json under {experiment_dir}"
        )

    return found


def load_labels(path):
    if not path:
        return {}, None

    data = load_json(path)
    by_revision = {}

    for item in data.get("labels", []):
        key = revision(item, f"labels {path}")
        by_revision.setdefault(key, []).append(item.get("test_id"))

    return (
        {
            key: unique_ids(ids, f"labels for {key[1][:10]}")
            for key, ids in by_revision.items()
        },
        data.get("approved_by"),
    )


def load_executions(directory):
    records = {}

    if not directory:
        return records

    files = sorted(Path(directory).glob("*.json"))

    if not files:
        raise FileNotFoundError(f"No execution records in {directory}")

    for path in files:
        data = load_json(path)
        key = (*revision(data, path.name), data.get("arm_id"))

        if key in records:
            raise ValueError(f"{path.name}: second record for {key}")

        records[key] = unique_ids(
            data.get("executed_test_ids", []), path.name
        )

    return records


def proxy_reference(fix_dir, path_map, inventory):
    """Tests in files that the path map names for changed source files."""

    report = fix_dir / "change_report.json"

    if not path_map or not report.is_file():
        return None

    test_files = set()

    for change in load_json(report).get("changed_files", []):
        for key in ("file", "old_path", "new_path"):
            test_files.update(path_map.get(change.get(key), []))

    return {i for i in inventory if i.split("::", 1)[0] in test_files}


def evaluate_arm(path, arm):
    """Validate one result and return (revision, inventory, selected, data)."""

    data = load_json(path)
    key = revision(data, str(path))

    if data.get("arm_id") != arm:
        raise ValueError(f"{path}: arm_id does not match folder arm_{arm}")

    decisions = data.get("decisions")

    if not decisions:
        raise ValueError(
            f"{path}: no per-test decisions; regenerate it with the "
            "current selector."
        )

    inventory = unique_ids((d["test_id"] for d in decisions), str(path))
    selected = unique_ids(
        (t["test_id"] for t in data["selected_tests"]), str(path)
    )
    # `decision` is what gets executed; `candidate_decision` is the selection.
    run = {
        d["test_id"] for d in decisions
        if d.get("candidate_decision", d["decision"]) != "SKIP"
    }

    if selected != run:
        raise ValueError(f"{path}: decisions and selected_tests disagree.")

    return key, inventory, selected, data


def evaluate(experiment_dir, path_map=None, labels=None, executions=None):
    labels, approved_by = labels or ({}, None)
    executions = executions or {}
    rows, missed, warnings = [], [], []
    used_executions = set()

    for fix_dir in find_fix_dirs(experiment_dir):

        results = {}

        for arm in ARMS:
            path = fix_dir / f"arm_{arm}" / "hybrid_results.json"

            if not path.is_file():
                continue

            data = load_json(path)

            # A refused run with no inventory has nothing to measure.
            if data.get("status") == "REFUSED" and not data.get("decisions"):
                warnings.append(f"{fix_dir.name}: arm {arm} was refused.")
                continue

            results[arm] = evaluate_arm(path, arm)

        if not results:
            continue

        # Arms are comparable only on the same revisions and inventory.
        if len({(key, frozenset(inv)) for key, inv, _, _ in results.values()}) != 1:
            raise ValueError(
                f"{fix_dir.name}: arms use different revisions or inventories."
            )

        for arm in ARMS:
            if arm not in results:
                warnings.append(f"{fix_dir.name}: arm {arm} is missing.")

        key, inventory, _, _ = next(iter(results.values()))
        proxy = proxy_reference(fix_dir, path_map, inventory)
        faults = labels.get(key)

        if faults is not None and faults - inventory:
            raise ValueError(
                f"{fix_dir.name}: labelled tests not in the inventory: "
                f"{sorted(faults - inventory)[:5]}"
            )

        for arm, (_, _, selected, data) in results.items():

            row = {
                "experiment": fix_dir.name,
                "arm": arm,
                "base_commit": key[0],
                "head_commit": key[1],
                "full_suite": len(inventory),
                "selected": len(selected),
                "reduction_percent": percent(
                    len(inventory) - len(selected), len(inventory)
                ),
                "completeness": data.get("analysis_completeness"),
                "execution_safe": data.get("execution_safe"),
                "analysis_seconds": data.get("analysis_seconds"),
                "proxy_reference": None,
                "proxy_recall_percent": None,
                "fault_revealing": None,
                "fault_revealing_missed": None,
                "fault_recall_percent": None,
                "execution_action": data.get("execution", {}).get("action"),
                "dispatched": None,
                "dispatched_fault_recall_percent": None,
                "executed": None,
                "not_executed": None,
                "executed_not_requested": None,
            }

            if proxy is not None:
                row["proxy_reference"] = len(proxy)
                row["proxy_recall_percent"] = percent(
                    len(proxy & selected), len(proxy)
                )

            if faults is not None:
                lost = sorted(faults - selected)
                row["fault_revealing"] = len(faults)
                row["fault_revealing_missed"] = len(lost)
                row["fault_recall_percent"] = percent(
                    len(faults) - len(lost), len(faults)
                )
                missed.extend(
                    {
                        "experiment": fix_dir.name,
                        "arm": arm,
                        "base_commit": key[0],
                        "head_commit": key[1],
                        "test_id": test_id,
                        "review_status": "OPEN",
                        "review_notes": "",
                    }
                    for test_id in lost
                )

            # What M2 is asked to run can differ from the research
            # selection, so the two are measured separately.
            requested = selected

            if "execution" in data:
                ids_file = fix_dir / f"arm_{arm}" / "selected_ids.txt"
                requested = (
                    unique_ids(
                        ids_file.read_text(encoding="utf-8").split("\n")[:-1],
                        str(ids_file),
                    )
                    if data["execution"]["test_count"] else set()
                )

                if len(requested) != data["execution"]["test_count"]:
                    raise ValueError(
                        f"{ids_file}: does not match execution.test_count."
                    )

                row["dispatched"] = len(requested)

                if faults is not None and requested:
                    row["dispatched_fault_recall_percent"] = percent(
                        len(faults & requested), len(faults)
                    )

            executed = executions.get((*key, arm))

            if executed is not None:
                used_executions.add((*key, arm))
                row["executed"] = len(executed)
                row["not_executed"] = sorted(requested - executed)
                row["executed_not_requested"] = sorted(executed - requested)

            rows.append(row)

        if faults is None:
            warnings.append(f"{fix_dir.name}: no fault-revealing labels.")

    if labels and not approved_by:
        warnings.append(
            "Labels are NOT approved by M5: fault recall is preliminary."
        )

    if not executions:
        warnings.append("No M2 execution records were supplied.")

    for key in set(executions) - used_executions:
        warnings.append(
            f"Execution record matches no result: {key[1][:10]} arm {key[2]}"
        )

    return {
        "label_status": (
            "none" if not labels
            else "approved" if approved_by
            else "unapproved"
        ),
        "labels_approved_by": approved_by,
        "results": rows,
        "missed_fault_revealing_tests": missed,
        "warnings": warnings,
        "note": (
            "proxy_recall_percent is measured against path_test_map.json and "
            "is not ground truth."
        ),
    }


def write_outputs(report, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)

    (output_dir / "evaluation_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if not report["results"]:
        return

    with (output_dir / "evaluation_summary.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(file, fieldnames=list(report["results"][0]))
        writer.writeheader()

        for row in report["results"]:
            writer.writerow({
                name: len(value) if isinstance(value, list) else value
                for name, value in row.items()
            })


def main():
    parser = argparse.ArgumentParser(description="Evaluate test selections.")
    parser.add_argument("--experiment-dir", required=True)
    parser.add_argument(
        "--path-map-file",
        default=str(ROOT / "experiments" / "m4" / "path_test_map.json"),
    )
    parser.add_argument("--labels", help="Fault-revealing labels (M5).")
    parser.add_argument("--execution-dir", help="Execution records (M2).")
    parser.add_argument("--output-dir")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    output_dir = Path(
        args.output_dir or Path(args.experiment_dir) / "evaluation"
    )

    if (output_dir / "evaluation_report.json").exists() and not args.overwrite:
        raise FileExistsError(
            f"{output_dir} already has a report; pass --overwrite."
        )

    report = evaluate(
        args.experiment_dir,
        load_json(args.path_map_file),
        load_labels(args.labels),
        load_executions(args.execution_dir),
    )
    write_outputs(report, output_dir)

    print(f"{'experiment':10} arm selected/full  proxy%  fault%")

    for row in report["results"]:
        print(
            f"{row['experiment']:10} {row['arm']:3} "
            f"{row['selected']:4}/{row['full_suite']:<8} "
            f"{str(row['proxy_recall_percent']):7} "
            f"{row['fault_recall_percent']}"
        )

    for warning in report["warnings"]:
        print("WARNING:", warning)

    print("Report:", output_dir)


if __name__ == "__main__":
    try:
        main()

    except (OSError, ValueError, KeyError) as error:
        print(f"EVALUATION FAILED: {error}", file=sys.stderr)
        sys.exit(1)
