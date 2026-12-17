#!/usr/bin/env python3
"""
Smart Test Impact Engine - Evaluation (M3 Static + Hybrid)

Reads the seven project JSON files from:
D:\\GP\\static_analysis_member_3\\src\\output

Creates:
- evaluation_report.json
- evaluation_summary.csv

This version uses ONLY path_test_map.json to build the candidate reference set.
impact_report.json caller records are intentionally ignored.

The candidate set is an evidence-based proxy, not independently proven ground truth.
Its completeness depends on the path map and the test records available in
m4_results.json. Do not report proxy precision/recall as final scientific accuracy
without independent validation (e.g. mutation-killing tests or historical bug tests).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

BASE_DIR = Path(r"D:\GP\static_analysis_member_3\src\output")

FILES = {
    "change_report": "change_report.json",
    "hybrid": "hybrid_results.json",
    "impact": "impact_report.json",
    "m4": "m4_results.json",
    "path_map": "path_test_map.json",
    "static": "selected_tests.json",
    "symbols": "symbol_analysis.json",
}

OUTPUT_JSON = BASE_DIR / "evaluation_report.json"
OUTPUT_CSV = BASE_DIR / "evaluation_summary.csv"


def load_json(name: str) -> Any:
    path = BASE_DIR / FILES[name]
    if not path.is_file():
        raise FileNotFoundError(f"Missing input file: {path}")
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            return json.load(f)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path.name}: {exc}") from exc


def walk(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def norm_path(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip().replace("\\", "/")
    value = re.sub(r"^[A-Za-z]:", "", value)
    value = value.lstrip("/")
    # Keep repository-relative path from known project folders.
    low = value.lower()
    for marker in ("tests/", "src/"):
        pos = low.find(marker)
        if pos >= 0:
            value = value[pos:]
            break
    return value.strip("./").lower()


def file_to_module(value: Any) -> str:
    path = norm_path(value)
    if path.endswith(".py"):
        path = path[:-3]
    return path.replace("/", ".")


def normalize_test_id(raw: Any, obj: dict | None = None) -> str:
    obj = obj or {}
    test_file = obj.get("test_file") or obj.get("file") or obj.get("path")
    test_name = obj.get("test_name") or obj.get("name")
    class_name = obj.get("class_name") or obj.get("test_class")

    if isinstance(test_file, str) and isinstance(test_name, str):
        module = file_to_module(test_file)
        parts = [module]
        if isinstance(class_name, str) and class_name:
            parts.append(class_name)
        parts.append(test_name)
        return "::".join(parts).lower()

    if not isinstance(raw, str) or not raw.strip():
        return ""

    raw = raw.strip().replace("\\", "/")
    if "::" not in raw:
        return raw.lower()

    left, *right = raw.split("::")
    if left.endswith(".py") or "/" in left:
        left = file_to_module(left)
    else:
        left = left.replace("/", ".")
    return "::".join([left, *right]).lower()


def extract_test_records(data: Any) -> dict[str, dict]:
    records: dict[str, dict] = {}
    for obj in walk(data):
        raw_id = (
            obj.get("test_id")
            or obj.get("nodeid")
            or obj.get("pytest_id")
            or obj.get("id")
        )
        test_name = obj.get("test_name")
        test_file = obj.get("test_file") or obj.get("file")
        looks_like_test = (
            isinstance(raw_id, str)
            and ("::" in raw_id or raw_id.lower().startswith("test"))
        ) or (
            isinstance(test_name, str)
            and test_name.startswith("test")
            and isinstance(test_file, str)
        )
        if looks_like_test:
            test_id = normalize_test_id(raw_id, obj)
            if test_id:
                records[test_id] = obj
    return records


def extract_total_tests(data: Any) -> int | None:
    keys = {"total_tests", "total_test_count", "all_tests_count", "collected_tests"}
    for obj in walk(data):
        for key in keys:
            value = obj.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    return None


def extract_changed_files(data: Any) -> set[str]:
    changed = set()
    accepted = {
        "changed_files", "files", "modified_files",
        "added_files", "deleted_files", "renamed_files",
    }
    for obj in walk(data):
        for key in accepted:
            value = obj.get(key)
            if isinstance(value, list):
                for item in value:
                    candidate = item
                    if isinstance(item, dict):
                        candidate = (
                            item.get("path") or item.get("file")
                            or item.get("filename") or item.get("new_path")
                            or item.get("old_path")
                        )
                    path = norm_path(candidate)
                    if path:
                        changed.add(path)
    return changed


def extract_path_map(data: Any) -> dict[str, set[str]]:
    mapping: dict[str, set[str]] = defaultdict(set)

    # Shape used in the user's sample:
    # {"src/black/module.py": ["tests/test_module.py", ...]}
    if isinstance(data, dict):
        for source, tests in data.items():
            if isinstance(tests, list):
                source_path = norm_path(source)
                for test in tests:
                    if isinstance(test, str):
                        test_path = norm_path(test)
                        if source_path and test_path:
                            mapping[source_path].add(test_path)
                    elif isinstance(test, dict):
                        test_path = norm_path(
                            test.get("test_file") or test.get("path") or test.get("file")
                        )
                        if source_path and test_path:
                            mapping[source_path].add(test_path)

    # Alternative nested shape.
    for obj in walk(data):
        source = obj.get("source_file") or obj.get("source_path")
        tests = obj.get("tests") or obj.get("test_files")
        if isinstance(source, str) and isinstance(tests, list):
            for test in tests:
                test_path = norm_path(test if isinstance(test, str) else (
                    test.get("test_file") or test.get("path") or test.get("file")
                    if isinstance(test, dict) else None
                ))
                if test_path:
                    mapping[norm_path(source)].add(test_path)

    return mapping


def extract_impact_test_evidence(data: Any) -> tuple[set[str], set[str], list[str]]:
    """
    Extract explicit test IDs and test-file paths from impact_report.
    Does not treat changed_functions as tests.
    """
    test_ids: set[str] = set()
    test_files: set[str] = set()
    evidence_keys = {
        "affected_tests", "impacted_tests", "related_tests",
        "selected_tests", "test_ids", "tests",
        "affected_test_files", "impacted_test_files", "test_files",
    }

    for obj in walk(data):
        for key in evidence_keys:
            value = obj.get(key)
            if not isinstance(value, list):
                continue
            for item in value:
                if isinstance(item, str):
                    if "::" in item or item.lower().startswith("tests."):
                        normalized = normalize_test_id(item)
                        if normalized:
                            test_ids.add(normalized)
                    elif "test" in item.lower() and item.lower().endswith(".py"):
                        test_files.add(norm_path(item))
                elif isinstance(item, dict):
                    raw_id = (
                        item.get("test_id") or item.get("nodeid")
                        or item.get("pytest_id") or item.get("id")
                    )
                    if isinstance(raw_id, str) and "::" in raw_id:
                        test_ids.add(normalize_test_id(raw_id, item))
                    file_path = (
                        item.get("test_file") or item.get("file")
                        or item.get("path")
                    )
                    if isinstance(file_path, str) and "test" in file_path.lower():
                        test_files.add(norm_path(file_path))
    return test_ids, test_files, sorted(evidence_keys)


def map_records_by_file(records: dict[str, dict]) -> dict[str, set[str]]:
    by_file: dict[str, set[str]] = defaultdict(set)
    for test_id, obj in records.items():
        path = obj.get("test_file") or obj.get("file") or obj.get("path")
        if isinstance(path, str):
            by_file[norm_path(path)].add(test_id)
        else:
            module = test_id.split("::", 1)[0]
            if module.startswith("tests."):
                by_file[(module.replace(".", "/") + ".py").lower()].add(test_id)
    return by_file


def expand_test_files(test_files: set[str], records: dict[str, dict]) -> set[str]:
    by_file = map_records_by_file(records)
    result: set[str] = set()
    for target in test_files:
        if target in by_file:
            result.update(by_file[target])
            continue
        # Permit suffix matching where absolute/relative prefixes differ.
        for actual, ids in by_file.items():
            if actual.endswith(target) or target.endswith(actual):
                result.update(ids)
    return result


def percent(n: int, d: int) -> float | None:
    return round(n * 100.0 / d, 2) if d else None


def main() -> int:
    # Load only the files required for Path Test Map-based evaluation.
    # impact_report.json and symbol_analysis.json are intentionally excluded.
    required_files = ("change_report", "hybrid", "m4", "path_map", "static")
    data = {name: load_json(name) for name in required_files}

    hybrid = extract_test_records(data["hybrid"])
    dynamic = extract_test_records(data["m4"])
    static = extract_test_records(data["static"])

    H, D, S = set(hybrid), set(dynamic), set(static)
    total_tests = extract_total_tests(data["m4"])

    changed_files = extract_changed_files(data["change_report"])
    path_map = extract_path_map(data["path_map"])

    # Only source files changed between base and head should contribute to
    # the path-map reference set.
    matched_sources = {
        source: tests for source, tests in path_map.items()
        if any(source.endswith(changed) or changed.endswith(source)
               for changed in changed_files)
    }
    path_test_files = set().union(*matched_sources.values()) if matched_sources else set()
    path_candidates = expand_test_files(path_test_files, dynamic)

    # Path Test Map is the ONLY source used to build the candidate reference.
    # impact_report.json callers are deliberately ignored.
    expected_proxy = path_candidates

    matched = H & expected_proxy
    missed_proxy = expected_proxy - H
    outside_proxy = H - expected_proxy

    # Set consistency: Hybrid should equal the M4 + M3 union in the current
    # implementation (unless fallback adds tests).
    selector_union = D | S

    warnings = []
    if total_tests is None:
        warnings.append("Could not find total_tests in m4_results.json.")
    if not changed_files:
        warnings.append("No changed files recognized in change_report.json.")
    if not matched_sources:
        warnings.append(
            "No changed source files matched path_test_map keys. "
            "Check path normalization or path_test_map schema."
        )
    if not path_candidates:
        warnings.append(
            "No individual test IDs could be expanded from path_test_map. "
            "The map may only identify test files; use pytest collection to expand all tests."
        )
    if H != selector_union:
        warnings.append("Hybrid does not exactly equal M4 Dynamic ∪ M3 Static.")
    if total_tests is not None and total_tests < len(H):
        warnings.append("total_tests is smaller than Hybrid selected count; check input schemas.")

    report = {
        "summary": {
            "total_tests_in_repository": total_tests,
            "hybrid_selected_tests": len(H),
            "candidate_expected_tests_proxy": len(expected_proxy),
            "candidate_tests_hybrid_selected": len(matched),
            "candidate_tests_hybrid_missed": len(missed_proxy),
            "hybrid_tests_outside_candidate_reference": len(outside_proxy),
            "selection_reduction_count": (
                total_tests - len(H) if total_tests is not None else None
            ),
            "selection_reduction_percent": (
                percent(total_tests - len(H), total_tests)
                if total_tests is not None and total_tests >= len(H) else None
            ),
            "candidate_recall_proxy_percent": percent(len(matched), len(expected_proxy)),
            "candidate_precision_proxy_percent": percent(len(matched), len(H)),
        },
        "reference_set_construction": {
            "method": (
                "Only path_test_map test files mapped from changed source files, "
                "expanded into individual test IDs using the available M4 test records. "
                "impact_report.json is not used."
            ),
            "changed_source_files_detected": len(changed_files),
            "changed_source_files_matched_in_path_map": len(matched_sources),
            "path_map_test_files": len(path_test_files),
            "path_map_individual_test_ids_expanded": len(path_candidates),
            "impact_report_used": False,
            "candidate_expected_test_ids": sorted(expected_proxy),
            "warning": (
                "This is a Path Test Map-based candidate reference, not independent "
                "ground truth. Its completeness depends on path_test_map coverage "
                "and on the test records available in m4_results.json."
            ),
        },
        "hybrid_comparison": {
            "correctly_included_against_proxy": sorted(matched),
            "candidate_tests_missed_by_hybrid": sorted(missed_proxy),
            "hybrid_tests_not_in_candidate_reference": sorted(outside_proxy),
        },
        "selector_consistency": {
            "m4_dynamic_count": len(D),
            "m3_static_count": len(S),
            "dynamic_static_overlap": len(D & S),
            "dynamic_static_union_count": len(selector_union),
            "hybrid_count": len(H),
            "hybrid_equals_dynamic_union_static": H == selector_union,
            "hybrid_missing_from_union": sorted(selector_union - H),
            "hybrid_extra_vs_union": sorted(H - selector_union),
            "static_only_count": len(S - D),
            "dynamic_only_count": len(D - S),
        },
        "warnings": warnings,
        "interpretation": {
            "candidate_recall_proxy": (
                "Of the tests identified by Path Test Map for changed source files, "
                "the percentage included by Hybrid."
            ),
            "candidate_precision_proxy": (
                "Of the tests selected by Hybrid, the percentage present in the "
                "available path/impact evidence."
            ),
            "not_final_accuracy": (
                "These proxy metrics are not final Precision/Recall because the "
                "reference set is not independently validated."
            ),
        },
    }

    OUTPUT_JSON.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    rows = [
        ("Total tests in repository", total_tests),
        ("Hybrid selected", len(H)),
        ("Candidate expected tests (proxy)", len(expected_proxy)),
        ("Expected candidates selected by Hybrid", len(matched)),
        ("Expected candidates missed by Hybrid", len(missed_proxy)),
        ("Hybrid selections outside candidate reference", len(outside_proxy)),
        ("Selection reduction count", total_tests - len(H) if total_tests is not None else ""),
        ("Selection reduction percent", report["summary"]["selection_reduction_percent"]),
        ("Candidate Recall (proxy) %", report["summary"]["candidate_recall_proxy_percent"]),
        ("Candidate Precision (proxy) %", report["summary"]["candidate_precision_proxy_percent"]),
        ("Path-map candidate tests", len(path_candidates)),
        ("M4 Dynamic selected", len(D)),
        ("M3 Static selected", len(S)),
        ("Dynamic/Static overlap", len(D & S)),
        ("Hybrid equals Dynamic union Static", H == selector_union),
    ]
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(rows)

    print("\n=== SMART TEST IMPACT ENGINE: EVALUATION ===")
    print(f"Total tests in repository:             {total_tests if total_tests is not None else 'NOT FOUND'}")
    print(f"Hybrid selected:                       {len(H)}")
    print(f"Candidate expected tests (proxy):      {len(expected_proxy)}")
    print(f"Expected candidates selected:          {len(matched)}")
    print(f"Expected candidates missed:            {len(missed_proxy)}")
    print(f"Hybrid outside candidate reference:    {len(outside_proxy)}")
    print(f"Selection reduction:                   {report['summary']['selection_reduction_percent']}%")
    print(f"Candidate Recall (proxy):              {report['summary']['candidate_recall_proxy_percent']}%")
    print(f"Candidate Precision (proxy):           {report['summary']['candidate_precision_proxy_percent']}%")
    print(f"\nHybrid == M4 ∪ M3:                     {H == selector_union}")
    print(f"Evaluation JSON: {OUTPUT_JSON}")
    print(f"Evaluation CSV:  {OUTPUT_CSV}")

    if warnings:
        print("\nWARNINGS:")
        for warning in warnings:
            print(f"- {warning}")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\nEVALUATION FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
