
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = ROOT / "src" / "output"

M4_FILE = OUTPUT_DIR / "m4_results.json"
STATIC_FILE = OUTPUT_DIR / "selected_tests.json"

FINAL_FILE = OUTPUT_DIR / "hybrid_results.json"

PROJECT = ROOT / "black"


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

    if not file_path.is_file():
        raise FileNotFoundError(
            f"Input file not found: {file_path}"
        )

    try:
        with open(file_path, "r", encoding="utf-8") as file:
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

    print(f"\nValidating {source_name} data...")

    if not isinstance(data, (dict, list)):
        raise ValueError(
            f"{source_name}: JSON must contain an object or a list."
        )

    if isinstance(data, dict):

        if "selected_tests" not in data:
            raise ValueError(
                f"{source_name}: Missing 'selected_tests' field."
            )

        items = data["selected_tests"]

        for commit_field in ("base_commit", "head_commit"):

            commit_value = data.get(commit_field)

            if commit_value is not None and not isinstance(
                commit_value, str
            ):
                raise ValueError(
                    f"{source_name}: '{commit_field}' must be a string."
                )

    else:
        items = data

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

    print(f"{source_name} validation passed.")
    print(f"Tests found: {len(items)}")

    return True


def validate_commit_compatibility(m4_data, static_data):

    print("\nValidating commit compatibility...")

    if not isinstance(m4_data, dict):
        return True

    if not isinstance(static_data, dict):
        return True

    for commit_field in ("base_commit", "head_commit"):

        m4_commit = m4_data.get(commit_field)
        static_commit = static_data.get(commit_field)

        if m4_commit and static_commit:

            if m4_commit != static_commit:
                raise ValueError(
                    f"Commit mismatch for '{commit_field}'.\n"
                    f"M4: {m4_commit}\n"
                    f"Static: {static_commit}"
                )

    print("Commit compatibility validation passed.")

    return True


# --------------------------------------------------
# Independent Source Loading
# --------------------------------------------------

def load_source(file_path, source_name):

    try:
        print(f"\nLoading {source_name} results...")

        data = load_json(file_path)

        validate_input_data(data, source_name)

        return {
            "available": True,
            "data": data,
            "error": None,
        }

    except (FileNotFoundError, ValueError) as error:

        print(f"\n{source_name} is unavailable:")
        print(error)

        return {
            "available": False,
            "data": None,
            "error": str(error),
        }


# --------------------------------------------------
# Test Extraction
# --------------------------------------------------

def extract_tests(data):

    if isinstance(data, list):
        items = data

    elif isinstance(data, dict):
        items = data["selected_tests"]

    else:
        raise ValueError("Invalid JSON structure.")

    result = {}

    for item in items:

        if isinstance(item, dict):
            test_id = item.get("test_id")
            distance = item.get("distance")
            test_name = item.get("test_name")
            test_file = item.get("test_file")
            reason = item.get("reason")

        else:
            test_id = item
            distance = None
            test_name = None
            test_file = None
            reason = None

        normalized = normalize_test_id(test_id)

        result[normalized] = {
            "distance": distance,
            "test_name": test_name,
            "test_file": test_file,
            "reason": reason,
        }

    return result


# --------------------------------------------------
# Metadata Building
# --------------------------------------------------

def build_test_metadata(test_id, m4_tests, static_tests):

    metadata = m4_tests.get(test_id, {})

    if not metadata:
        metadata = static_tests.get(test_id, {})

    test_name = metadata.get("test_name")

    if not test_name:
        test_name = test_id.split("::")[-1]

    test_file = metadata.get("test_file")

    if not test_file:

        relative_path = (
            test_id.split("::", 1)[0].replace(".", "/") + ".py"
        )

        test_file = str(
            (PROJECT / relative_path).resolve()
        )

    return {
        "test_id": test_id,
        "test_name": test_name,
        "test_file": test_file,
    }


# --------------------------------------------------
# Hybrid Reason
# --------------------------------------------------

def build_hybrid_reason(test_id, m4_tests, static_tests):

    reasons = []

    if test_id in static_tests:
        reasons.append("STATIC_DEPENDENCY")

    if test_id in m4_tests:

        m4_reason = m4_tests[test_id].get("reason")

        if m4_reason:
            reasons.append(m4_reason)
        else:
            reasons.append("M4_SELECTION")

    reasons = list(dict.fromkeys(reasons))

    return "_AND_".join(reasons)


# --------------------------------------------------
# Full Test Suite Selection
# --------------------------------------------------

def collect_full_test_suite():

    print("\nCollecting the Full Test Suite...")

    tests_directory = PROJECT / "tests"

    if not tests_directory.is_dir():
        raise RuntimeError(
            f"Tests directory not found: {tests_directory}"
        )

    command = [
        sys.executable,
        "-m",
        "pytest",
        "--collect-only",
        "-q",
        str(tests_directory),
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
            "Could not collect the Full Test Suite.\n"
            f"Pytest output:\n{process.stdout}\n{process.stderr}"
        )

    selected_tests = {}

    for line in process.stdout.splitlines():

        line = line.strip()

        # Pytest node IDs contain ::
        if "::" not in line:
            continue

        normalized = normalize_test_id(line)

        if normalized in selected_tests:
            continue

        test_file = line.split("::", 1)[0].replace("\\", "/")

        if not Path(test_file).is_absolute():
            test_file = str((PROJECT / test_file).resolve())

        selected_tests[normalized] = {
            "test_id": normalized,
            "test_name": normalized.split("::")[-1],
            "test_file": test_file,
            "distance": None,
            "reason": "FULL_TEST_SUITE",
        }

    if not selected_tests:
        raise RuntimeError(
            "Pytest completed but no test cases were collected."
        )

    print(f"Full Test Suite collected: {len(selected_tests)} tests.")

    return selected_tests


# --------------------------------------------------
# Selection Strategy
# --------------------------------------------------

def select_strategy(m4_source, static_source):

    m4_available = m4_source["available"]
    static_available = static_source["available"]

    # Both sources are valid
    if m4_available and static_available:

        m4_data = m4_source["data"]
        static_data = static_source["data"]

        try:
            validate_commit_compatibility(
                m4_data,
                static_data,
            )

            return "HYBRID", None

        except ValueError as error:

            return "FULL_TEST_SUITE", str(error)

    # Static only
    if static_available:
        return (
            "STATIC_ONLY",
            "M4 results are unavailable or invalid.",
        )

    # Dynamic only
    if m4_available:
        return (
            "DYNAMIC_ONLY",
            "Static Analysis results are unavailable or invalid.",
        )

    # Both unavailable
    return (
        "FULL_TEST_SUITE",
        "Both M3 and M4 results are unavailable or invalid.",
    )


# --------------------------------------------------
# Build Selected Tests
# --------------------------------------------------

def build_selected_tests(strategy, m4_tests, static_tests):

    if strategy == "HYBRID":

        final_test_ids = set(m4_tests) | set(static_tests)

    elif strategy == "STATIC_ONLY":

        final_test_ids = set(static_tests)

    elif strategy == "DYNAMIC_ONLY":

        final_test_ids = set(m4_tests)

    elif strategy == "FULL_TEST_SUITE":

        full_suite = collect_full_test_suite()

        return [
            full_suite[test_id]
            for test_id in sorted(full_suite)
        ]

    else:
        raise ValueError(
            f"Unknown selection strategy: {strategy}"
        )

    selected_tests = []

    for test_id in sorted(final_test_ids):

        metadata = build_test_metadata(
            test_id,
            m4_tests,
            static_tests,
        )

        distance = static_tests.get(
            test_id, {}
        ).get("distance")

        reason = build_hybrid_reason(
            test_id,
            m4_tests,
            static_tests,
        )

        selected_tests.append({
            **metadata,
            "distance": distance,
            "reason": reason,
        })

    return selected_tests


# --------------------------------------------------
# Hybrid Execution
# --------------------------------------------------

def run_hybrid():

    print("\n" + "=" * 55)
    print("HYBRID SELECTION ENGINE")
    print("=" * 55)

    # 1. Load and validate each source independently
    m4_source = load_source(M4_FILE, "M4")
    static_source = load_source(STATIC_FILE, "Static Analysis")

    # 2. Decide which selection strategy to use
    strategy, fallback_reason = select_strategy(
        m4_source,
        static_source,
    )

    print("\nSelected Strategy:", strategy)

    if fallback_reason:
        print("Fallback Reason:", fallback_reason)

    # 3. Extract available tests
    m4_tests = {}

    static_tests = {}

    if m4_source["available"]:
        m4_tests = extract_tests(m4_source["data"])

    if static_source["available"]:
        static_tests = extract_tests(static_source["data"])

    # 4. Build final selected tests
    selected_tests = build_selected_tests(
        strategy,
        m4_tests,
        static_tests,
    )

    # 5. Determine commit metadata
    m4_data = m4_source["data"] or {}
    static_data = static_source["data"] or {}

    base_commit = (
        m4_data.get("base_commit")
        or static_data.get("base_commit")
    )

    head_commit = (
        m4_data.get("head_commit")
        or static_data.get("head_commit")
    )

    # 6. Preserve M4 status when available
    selection_status = m4_data.get(
        "selection_status",
        "not_available",
    )

    # 7. Build final result
    result = {
        "selection_strategy": strategy,
        "fallback_reason": fallback_reason,
        "base_commit": base_commit,
        "head_commit": head_commit,
        "m4_tests_count": len(m4_tests),
        "static_tests_count": len(static_tests),
        "selected_tests_count": len(selected_tests),
        "selected_tests": selected_tests,
        "selection_status": selection_status,
    }

    # 8. Save output
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(
        FINAL_FILE,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False,
        )

    # 9. Print summary
    print("\n" + "=" * 55)
    print("SELECTION COMPLETED")
    print("=" * 55)

    print("Selection Strategy:", strategy)
    print("M4 tests:", len(m4_tests))
    print("Static tests:", len(static_tests))
    print("Final selected tests:", len(selected_tests))
    print("Status:", selection_status)

    if fallback_reason:
        print("Fallback Reason:", fallback_reason)

    print("Output:", FINAL_FILE)

    return result


if __name__ == "__main__":

    try:
        run_hybrid()

    except (RuntimeError, ValueError) as error:

        print("\n" + "=" * 55)
        print("SELECTION ENGINE FAILED")
        print("=" * 55)
        print(error)
