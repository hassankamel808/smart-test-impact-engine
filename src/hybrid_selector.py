
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "black"

DEFAULT_OUTPUT_DIR = ROOT / "src" / "output"

DEFAULT_M4_FILE = DEFAULT_OUTPUT_DIR / "m4_results.json"
DEFAULT_STATIC_FILE = DEFAULT_OUTPUT_DIR / "selected_tests.json"
DEFAULT_PATH_MAP_FILE = DEFAULT_OUTPUT_DIR / "path_test_map.json"


# --------------------------------------------------
# Test ID Normalization
# --------------------------------------------------

def normalize_test_id(test_id):

    test_id = str(test_id).replace("\\", "/").strip()

    if "::" not in test_id:
        return test_id

    test_file, test_name = test_id.split("::", 1)

    parts = test_file.split("/")

    if "tests" in parts:
        tests_index = parts.index("tests")
        test_file = "/".join(parts[tests_index:])

    test_file = test_file.replace("/", ".")

    if test_file.endswith(".py"):
        test_file = test_file[:-3]

    return f"{test_file}::{test_name}"


# --------------------------------------------------
# JSON Loading
# --------------------------------------------------

def load_json(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    try:
        with open(file_path, "r", encoding="utf-8-sig") as file:
            return json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON file: {file_path}\n"
            f"Line {error.lineno}, column {error.colno}: {error.msg}"
        )


# --------------------------------------------------
# Input Validation
# --------------------------------------------------

def validate_input_data(data, source_name):

    if not isinstance(data, dict):
        raise ValueError(f"{source_name}: JSON must contain an object.")

    if "selected_tests" not in data:
        raise ValueError(
            f"{source_name}: Missing 'selected_tests' field."
        )

    items = data["selected_tests"]

    if not isinstance(items, list):
        raise ValueError(
            f"{source_name}: 'selected_tests' must be a list."
        )

    for index, item in enumerate(items):

        if isinstance(item, str):
            test_id = item

        elif isinstance(item, dict):
            test_id = item.get("test_id")

        else:
            raise ValueError(
                f"{source_name}: Invalid test entry at index {index}."
            )

        if not isinstance(test_id, str) or not test_id.strip():
            raise ValueError(
                f"{source_name}: Invalid or missing test_id "
                f"at index {index}."
            )

        normalized = normalize_test_id(test_id)

        if "::" not in normalized:
            raise ValueError(
                f"{source_name}: Invalid test identifier: {test_id}"
            )

    for commit_field in ("base_commit", "head_commit"):

        commit_value = data.get(commit_field)

        if commit_value is not None and not isinstance(commit_value, str):
            raise ValueError(
                f"{source_name}: '{commit_field}' must be a string."
            )

    return True


def load_source(file_path, source_name):

    try:
        data = load_json(file_path)
        validate_input_data(data, source_name)

        print(f"{source_name}: loaded successfully.")

        return {
            "available": True,
            "data": data,
            "error": None,
        }

    except (FileNotFoundError, ValueError) as error:

        print(f"{source_name}: unavailable.")
        print(error)

        return {
            "available": False,
            "data": None,
            "error": str(error),
        }


# --------------------------------------------------
# Commit Compatibility
# --------------------------------------------------

def validate_commit_compatibility(m4_data, static_data):

    for commit_field in ("base_commit", "head_commit"):

        m4_commit = m4_data.get(commit_field)
        static_commit = static_data.get(commit_field)

        if not m4_commit or not static_commit:
            raise ValueError(
                f"Missing '{commit_field}' in one or both input files."
            )

        if m4_commit != static_commit:
            raise ValueError(
                f"Commit mismatch for '{commit_field}'.\n"
                f"M4: {m4_commit}\n"
                f"Static: {static_commit}"
            )

    return True


# --------------------------------------------------
# Test Extraction
# --------------------------------------------------

def extract_tests(data):

    result = {}

    for item in data.get("selected_tests", []):

        if isinstance(item, dict):

            test_id = item.get("test_id")
            test_name = item.get("test_name")
            test_file = item.get("test_file")

            reason = (
                item.get("reason")
                or item.get("reason_code")
                or item.get("selection_method")
            )

            distance = item.get("distance")

        else:

            test_id = item
            test_name = None
            test_file = None
            reason = None
            distance = None

        normalized = normalize_test_id(test_id)

        if normalized not in result:
            result[normalized] = {
                "test_name": test_name,
                "test_file": test_file,
                "reason": reason,
                "distance": distance,
            }

    return result


# --------------------------------------------------
# Test Metadata
# --------------------------------------------------

def build_test_metadata(test_id, m4_tests, static_tests):

    metadata = {}

    if test_id in m4_tests:
        metadata.update(m4_tests[test_id])

    if test_id in static_tests:

        static_metadata = static_tests[test_id]

        for key, value in static_metadata.items():
            if metadata.get(key) is None:
                metadata[key] = value

    test_name = metadata.get("test_name")

    if not test_name:
        test_name = test_id.split("::")[-1]

    test_file = metadata.get("test_file")

    if not test_file:

        relative_path = (
            test_id.split("::", 1)[0].replace(".", "/") + ".py"
        )

        test_file = str((PROJECT / relative_path).resolve())

    return {
        "test_id": test_id,
        "test_name": test_name,
        "test_file": test_file,
    }


# --------------------------------------------------
# Per-Test Reason Codes
# --------------------------------------------------

def build_test_reason(test_id, m4_tests, static_tests):

    reasons = []

    if test_id in static_tests:
        reasons.append("STATIC_DEPENDENCY")

    if test_id in m4_tests:

        dynamic_reason = m4_tests[test_id].get("reason")

        if dynamic_reason:
            reasons.append(str(dynamic_reason))
        else:
            reasons.append("DYNAMIC_COVERAGE")

    return list(dict.fromkeys(reasons))


# --------------------------------------------------
# Full Test Collection
# --------------------------------------------------

def collect_tests(test_files=None):

    if test_files:
        targets = [str(path) for path in sorted(test_files)]
    else:
        targets = [str(PROJECT / "tests")]

    command = [
        sys.executable,
        "-m",
        "pytest",
        "--collect-only",
        "-q",
        *targets,
    ]

    process = subprocess.run(
        command,
        cwd=PROJECT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    if process.returncode != 0:
        raise RuntimeError(
            "Could not collect tests.\n"
            f"Pytest output:\n{process.stdout}\n{process.stderr}"
        )

    collected = {}

    for line in process.stdout.splitlines():

        line = line.strip()

        if "::" not in line:
            continue

        normalized = normalize_test_id(line)

        if normalized in collected:
            continue

        test_file = line.split("::", 1)[0].replace("\\", "/")

        if not Path(test_file).is_absolute():
            test_file = str((PROJECT / test_file).resolve())

        collected[normalized] = {
            "test_id": normalized,
            "test_name": normalized.split("::")[-1],
            "test_file": test_file,
        }

    if not collected:
        raise RuntimeError("Pytest collected zero tests.")

    return collected


# --------------------------------------------------
# Path-Based Fallback
# --------------------------------------------------

def collect_path_fallback(m4_data, path_map_file):

    path_map = load_json(path_map_file)

    if not isinstance(path_map, dict):
        raise ValueError("Path test map must be a JSON object.")

    changed_files = m4_data.get("changed_files", [])

    if not isinstance(changed_files, list):
        raise ValueError("M4 changed_files must be a list.")

    mapped_test_files = set()

    for changed_file in changed_files:

        if not isinstance(changed_file, str):
            continue

        normalized_path = changed_file.replace("\\", "/")

        mapped_files = path_map.get(normalized_path, [])

        if not isinstance(mapped_files, list):
            continue

        for test_file in mapped_files:

            if not isinstance(test_file, str):
                continue

            test_file = test_file.replace("\\", "/")

            if not test_file.startswith("tests/"):
                continue

            mapped_test_files.add(test_file)

    if not mapped_test_files:
        return {}

    collected = collect_tests(mapped_test_files)

    result = {}

    for test_id, metadata in collected.items():

        result[test_id] = {
            **metadata,
            "reason": "PATH_BASED_FALLBACK",
            "distance": None,
        }

    return result


# --------------------------------------------------
# Full Test Suite Fallback
# --------------------------------------------------

def collect_full_test_suite():

    print("Fallback Tier 2: collecting the Full Test Suite.")

    collected = collect_tests()

    result = {}

    for test_id, metadata in collected.items():

        result[test_id] = {
            **metadata,
            "reason": "FULL_TEST_SUITE_FALLBACK",
            "distance": None,
        }

    return result


# --------------------------------------------------
# Hybrid Selection
# --------------------------------------------------

def build_hybrid_tests(m4_tests, static_tests):

    final_ids = set(m4_tests) | set(static_tests)

    selected_tests = []

    for test_id in sorted(final_ids):

        metadata = build_test_metadata(
            test_id,
            m4_tests,
            static_tests,
        )

        reasons = build_test_reason(
            test_id,
            m4_tests,
            static_tests,
        )

        selected_tests.append({
            **metadata,
            "reason_codes": reasons,
            "distance": static_tests.get(test_id, {}).get("distance"),
        })

    return selected_tests


# --------------------------------------------------
# Completeness
# --------------------------------------------------

def determine_completeness(
    m4_source,
    static_source,
    commit_error,
    m4_data,
):

    reasons = []

    if not m4_source["available"]:
        reasons.append("M4 input is unavailable or invalid.")

    if not static_source["available"]:
        reasons.append("Static input is unavailable or invalid.")

    if commit_error:
        reasons.append(commit_error)

    if m4_source["available"]:

        m4_status = str(
            m4_data.get("selection_status", "")
        ).lower()

        if m4_status and m4_status != "complete":
            reasons.append(
                f"M4 selection status is '{m4_status}'."
            )

        if not m4_status:
            reasons.append(
                "M4 selection_status was not provided."
            )

    if not m4_source["available"] and not static_source["available"]:
        reasons.append("Both selection sources are unavailable.")

    status = "complete" if not reasons else "partial"

    return {
        "status": status,
        "reason": "; ".join(dict.fromkeys(reasons)) if reasons else None,
    }


# --------------------------------------------------
# Hybrid Runner
# --------------------------------------------------

def run_hybrid(
    arm,
    m4_file,
    static_file,
    output_dir,
    path_map_file,
):

    start_time = time.perf_counter()

    print("\n" + "=" * 55)
    print("HYBRID SELECTION ENGINE")
    print("=" * 55)

    print("Arm:", arm)
    print("Fallback:", "ON" if arm == "D" else "OFF")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    m4_source = load_source(m4_file, "M4")
    static_source = load_source(static_file, "Static Analysis")

    m4_data = m4_source["data"] or {}
    static_data = static_source["data"] or {}

    m4_tests = {}
    static_tests = {}

    if m4_source["available"]:
        m4_tests = extract_tests(m4_data)

    if static_source["available"]:
        static_tests = extract_tests(static_data)

    commit_error = None

    if m4_source["available"] and static_source["available"]:

        try:
            validate_commit_compatibility(m4_data, static_data)

        except ValueError as error:
            commit_error = str(error)
            print("\nCommit validation failed:")
            print(commit_error)

    evidence_valid = (
        m4_source["available"]
        and static_source["available"]
        and commit_error is None
    )

    if commit_error:
        # Do not combine results from different revisions.
        m4_tests = {}
        static_tests = {}

    elif not evidence_valid:
        # Arm C does not invent fallback tests.
        # Keep only the valid source, if one exists.
        pass

    fallback_used = False
    fallback_tier = None
    fallback_reason = None

    selected_tests = build_hybrid_tests(
        m4_tests,
        static_tests,
    )

    evidence_is_incomplete = (
        not evidence_valid
        or not selected_tests
        or (
            m4_source["available"]
            and str(m4_data.get("selection_status", "")).lower()
            not in ("complete",)
        )
    )

    # --------------------------------------------------
    # Arm D: Fallback ON
    # Tier 1: Path-Based
    # Tier 2: Full Test Suite
    # --------------------------------------------------

    if arm == "D" and evidence_is_incomplete:

        fallback_used = True

        fallback_reason = (
            commit_error
            or "Static and Dynamic evidence is incomplete or unavailable."
        )

        print("\nFallback activated.")
        print("Reason:", fallback_reason)

        path_tests = {}

        try:
            if m4_source["available"]:
                path_tests = collect_path_fallback(
                    m4_data,
                    path_map_file,
                )

        except (FileNotFoundError, ValueError, RuntimeError) as error:
            print("Path-Based fallback unavailable:", error)

        if path_tests:

            fallback_tier = "PATH_BASED"

            print(
                "Path-Based fallback tests:",
                len(path_tests),
            )

            merged = {
                item["test_id"]: item
                for item in selected_tests
            }

            for test_id, metadata in path_tests.items():

                if test_id not in merged:
                    merged[test_id] = {
                        **metadata,
                        "reason_codes": ["PATH_BASED_FALLBACK"],
                    }

                else:
                    reasons = merged[test_id].get("reason_codes", [])

                    if "PATH_BASED_FALLBACK" not in reasons:
                        reasons.append("PATH_BASED_FALLBACK")

                    merged[test_id]["reason_codes"] = reasons

            selected_tests = [
                merged[test_id]
                for test_id in sorted(merged)
            ]

        else:

            fallback_tier = "FULL_TEST_SUITE"

            print("Path-Based fallback produced no tests.")
            print("Using Full Test Suite fallback.")

            full_tests = collect_full_test_suite()

            selected_tests = []

            for test_id in sorted(full_tests):

                metadata = full_tests[test_id]

                selected_tests.append({
                    **metadata,
                    "reason_codes": ["FULL_TEST_SUITE_FALLBACK"],
                })

    completeness = determine_completeness(
        m4_source,
        static_source,
        commit_error,
        m4_data,
    )

    # A fallback can recover selection breadth, but it does not
    # make the original analysis evidence complete.
    if fallback_used and completeness["status"] == "partial":
        completeness["reason"] = (
            completeness["reason"]
            + " Fallback was applied to reduce the risk of missed tests."
        )

    base_commit = (
        m4_data.get("base_commit")
        or static_data.get("base_commit")
    )

    head_commit = (
        m4_data.get("head_commit")
        or static_data.get("head_commit")
    )

    analysis_seconds = time.perf_counter() - start_time

    per_test_reason_code = {
        item["test_id"]: item.get("reason_codes", [])
        for item in selected_tests
    }

    result = {
        "base_commit": base_commit,
        "head_commit": head_commit,
        "arm_id": arm,
        "selection_strategy": "HYBRID",
        "fallback_flag": fallback_used,
        "fallback_tier": fallback_tier,
        "fallback_reason": fallback_reason,
        "analysis_seconds": round(analysis_seconds, 6),
        "analysis_completeness": completeness["status"],
        "completeness_reason": completeness["reason"],
        "m4_tests_count": len(m4_tests),
        "static_tests_count": len(static_tests),
        "selected_tests_count": len(selected_tests),
        "per_test_reason_code": per_test_reason_code,
        "selected_tests": selected_tests,
    }

    output_file = output_dir / "hybrid_results.json"

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("\n" + "=" * 55)
    print("SELECTION COMPLETED")
    print("=" * 55)

    print("Arm:", arm)
    print("Selection Strategy: HYBRID")
    print("M4 tests:", len(m4_tests))
    print("Static tests:", len(static_tests))
    print("Final selected tests:", len(selected_tests))
    print("Fallback:", fallback_used)
    print("Fallback tier:", fallback_tier)
    print("Completeness:", completeness["status"])
    print("Analysis seconds:", round(analysis_seconds, 6))
    print("Output:", output_file)

    return result


# --------------------------------------------------
# CLI
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="Hybrid Test Selection Engine"
    )

    parser.add_argument(
        "--arm",
        choices=["C", "D"],
        default="C",
        help="C = fallback OFF, D = fallback ON",
    )

    parser.add_argument(
        "--m4-file",
        default=str(DEFAULT_M4_FILE),
    )

    parser.add_argument(
        "--static-file",
        default=str(DEFAULT_STATIC_FILE),
    )

    parser.add_argument(
        "--path-map-file",
        default=str(DEFAULT_PATH_MAP_FILE),
    )

    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
    )

    args = parser.parse_args()

    run_hybrid(
        arm=args.arm,
        m4_file=args.m4_file,
        static_file=args.static_file,
        output_dir=args.output_dir,
        path_map_file=args.path_map_file,
    )


if __name__ == "__main__":

    try:
        main()

    except (RuntimeError, ValueError, OSError) as error:

        print("\n" + "=" * 55)
        print("HYBRID SELECTION ENGINE FAILED")
        print("=" * 55)
        print(error)

        sys.exit(1)
