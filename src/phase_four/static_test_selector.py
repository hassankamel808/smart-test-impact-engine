
import hashlib
import json

from pathlib import Path


# =========================================================
# 1. TEST IDENTIFICATION
# =========================================================

def is_test_function(function):
    function_name = function.get("name", "")
    file_path = Path(
        function.get("file", "").replace("\\", "/")
    )

    return (
        function_name.startswith("test_")
        and "tests" in file_path.parts
    )


def get_relative_test_path(file_path, repo_root):
    """
    Convert an absolute or relative test path into a
    repository-relative POSIX path.
    """

    file_path = Path(file_path)
    repo_root = Path(repo_root)

    if file_path.is_absolute():
        try:
            file_path = file_path.relative_to(repo_root)
        except ValueError:
            # The file may include the repository directory
            # as part of its absolute path.
            parts = file_path.parts

            if "tests" not in parts:
                return None

            tests_index = parts.index("tests")
            file_path = Path(*parts[tests_index:])

    else:
        parts = file_path.parts

        if "tests" in parts:
            tests_index = parts.index("tests")
            file_path = Path(*parts[tests_index:])

    normalized_path = file_path.as_posix()

    if not normalized_path.startswith("tests/"):
        return None

    return normalized_path


def get_function_qualified_parts(function):
    """
    Extract the class/function path from the Phase 3 symbol.

    Example:
        tests.test_black::BlackTestCase.test_one_empty_line

    Returns:
        ["BlackTestCase", "test_one_empty_line"]
    """

    function_id = function.get("function_id", "")

    if "::" in function_id:
        qualified_name = function_id.split("::", 1)[1]

    else:
        qualified_name = function.get("qualified_name", "")

    if not qualified_name:
        return [function.get("name", "")]

    return [
        part
        for part in qualified_name.split(".")
        if part
    ]


# =========================================================
# 2. M2 CANONICAL INVENTORY
# =========================================================


def load_test_inventory(inventory_path):
    """
    Load M2 canonical pytest inventory.

    Supports:
    - Plain text: one pytest node ID per line.
    - JSON inventory.
    """

    inventory_path = Path(inventory_path)

    if inventory_path.suffix.lower() == ".txt":
        with inventory_path.open(
            "r",
            encoding="utf-8-sig"
        ) as file:
            canonical_ids = [
                line.strip()
                for line in file
                if line.strip()
            ]

        inventory_data = {}

    else:
        with inventory_path.open(
            "r",
            encoding="utf-8-sig"
        ) as file:
            inventory_data = json.load(file)

        if isinstance(inventory_data, list):
            inventory_items = inventory_data

        elif isinstance(inventory_data, dict):
            inventory_items = None

            for key in ("tests", "test_ids", "inventory"):
                if isinstance(inventory_data.get(key), list):
                    inventory_items = inventory_data[key]
                    break

            if inventory_items is None:
                raise ValueError(
                    "Could not find test list in M2 inventory."
                )

        else:
            raise ValueError(
                "Unsupported M2 inventory structure."
            )

        canonical_ids = []

        for item in inventory_items:
            if isinstance(item, str):
                test_id = item

            elif isinstance(item, dict):
                test_id = (
                    item.get("nodeid")
                    or item.get("test_id")
                    or item.get("pytest_id")
                )

            else:
                continue

            if test_id:
                canonical_ids.append(test_id)

    if not canonical_ids:
        raise ValueError(
            "M2 inventory is empty."
        )

    if any("::" not in test_id for test_id in canonical_ids):
        raise ValueError(
            "M2 inventory contains a value that is not a pytest node ID."
        )

    if len(canonical_ids) != len(set(canonical_ids)):
        raise ValueError(
            "M2 inventory contains duplicate IDs."
        )

    return canonical_ids, inventory_data


# =========================================================
# 3. MAP AST FUNCTIONS TO CANONICAL PYTEST IDS
# =========================================================

def map_function_to_inventory(
    function,
    canonical_ids,
    repo_root
):
    """
    Map one AST-discovered test function to exact M2 IDs.

    Parameterized cases are preserved because the returned
    IDs come directly from M2's inventory.

    Example:
        tests/test_user.py::test_delete[1]
        tests/test_user.py::test_delete[2]
    """

    test_file = function.get("file")

    if not test_file:
        return []

    relative_path = get_relative_test_path(
        test_file,
        repo_root
    )

    if not relative_path:
        return []

    qualified_parts = get_function_qualified_parts(function)

    if not qualified_parts:
        return []

    candidate_id = (
        relative_path
        + "::"
        + "::".join(qualified_parts)
    )

    matching_ids = []

    for canonical_id in canonical_ids:

        # Exact match for ordinary tests.
        if canonical_id == candidate_id:
            matching_ids.append(canonical_id)

        # Parameterized pytest cases.
        elif canonical_id.startswith(candidate_id + "["):
            matching_ids.append(canonical_id)

    return matching_ids


# =========================================================
# 4. STATIC TEST SELECTION
# =========================================================

def select_tests(
    impact_report,
    canonical_ids,
    repo_root
):
    """
    Extract affected pytest test cases and map them to
    M2's authoritative canonical inventory.
    """

    affected_functions = impact_report.get(
        "affected_functions",
        []
    )

    selected_tests = []
    seen_tests = set()
    unmapped_tests = []

    for function in affected_functions:

        if not is_test_function(function):
            continue

        matching_ids = map_function_to_inventory(
            function,
            canonical_ids,
            repo_root
        )

        if not matching_ids:
            unmapped_tests.append({
                "function_id": function.get("function_id"),
                "name": function.get("name"),
                "file": function.get("file"),
                "reason": "NOT_FOUND_IN_M2_INVENTORY"
            })
            continue

        for test_id in matching_ids:

            if test_id in seen_tests:
                continue

            seen_tests.add(test_id)

            selected_tests.append({
                "test_id": test_id,
                "test_name": function.get("name"),
                "test_file": get_relative_test_path(
                    function.get("file"),
                    repo_root
                ),
                "distance": function.get("distance"),
                "reason_codes": ["STATIC_DEPENDENCY"]
            })

    return selected_tests, unmapped_tests


# =========================================================
# 5. CHANGED AND NEW TESTS
# =========================================================

def select_changed_tests(symbol_report, canonical_ids, base_ids):
    """
    Changed tests have no trustworthy historical footprint, so they are
    selected from the change itself and not only from dependencies.

    Returns ({test_id: reason}, unmapped_changes).
    """

    selected = {}
    unmapped = []

    def add(ids, reason):
        for test_id in ids:
            selected.setdefault(test_id, reason)
        return bool(ids)

    def under(prefix):
        return [i for i in canonical_ids if i.startswith(prefix)]

    if base_ids is not None:
        add(
            [i for i in canonical_ids if i not in base_ids],
            "NEW_TEST_AT_HEAD",
        )

    for result in (symbol_report or {}).get("results", []):

        path = result.get("file", "").replace("\\", "/")
        status = result.get("status")

        if not path.startswith("tests/") or status == "deleted":
            continue

        name = Path(path).name

        if path.startswith("tests/data/"):
            token = f"[{Path(path).stem}]"

            if not add(
                [i for i in canonical_ids if i.endswith(token)],
                "CHANGED_TEST_DATA",
            ):
                unmapped.append({
                    "file": path,
                    "reason": "NO_TEST_ID_FOR_CHANGED_TEST_DATA",
                })

        elif name == "conftest.py":
            add(
                under(path.rsplit("/", 1)[0] + "/"),
                "CHANGED_TEST_SUPPORT",
            )

        elif not name.startswith("test_"):
            # Function changes in helpers are followed by the graph.
            if result.get("module_level_changed") or not path.endswith(".py"):
                add(under("tests/"), "CHANGED_TEST_SUPPORT")

        else:

            if status in {"added", "renamed"} or result.get(
                "module_level_changed"
            ):
                add(under(path + "::"), "CHANGED_TEST_FILE")
                continue

            symbols = result.get("symbols", {})
            changed = [
                symbol
                for category in ("added", "modified")
                for symbol in symbols.get(category, [])
            ]
            names = [
                symbol.get("head_qualified_name")
                or symbol.get("qualified_name")
                for symbol in changed
            ]

            for symbol, qualified in zip(changed, names):
                kind = symbol.get("type") or symbol.get("head_type") or ""
                candidate = f"{path}::{qualified.replace('.', '::')}"

                # A class counts only when no member explains its change.
                if "class" in kind:

                    if not any(
                        other.startswith(qualified + ".") for other in names
                    ):
                        add(under(candidate + "::"), "CHANGED_TEST_FILE")

                else:
                    add(
                        [
                            i for i in canonical_ids
                            if i == candidate
                            or i.startswith(candidate + "[")
                        ],
                        "CHANGED_TEST_FILE",
                    )

    return selected, unmapped


def explain_selection(impact_report, selected_count, unmapped_count):
    """Say why the static selection looks the way it does."""

    changed = [
        item for item in impact_report.get("changed_functions", [])
        if not item["function_id"].startswith("tests.")
    ]
    callers = impact_report.get("direct_callers", {})
    complete = impact_report.get("analysis_status") == "complete"

    if selected_count:
        outcome = "TESTS_SELECTED"
    elif unmapped_count:
        outcome = "MISSING_TEST_MAPPING"
    elif not complete:
        outcome = "EMPTY_WITH_INCOMPLETE_ANALYSIS"
    elif not changed:
        outcome = "NO_PRODUCTION_SYMBOL_CHANGED"
    else:
        outcome = "NO_STATIC_IMPACT"

    return {
        "outcome": outcome,
        "analysis_partial_reasons": impact_report.get("partial_reasons", []),
        "changed_production_symbols": [
            {
                "function_id": item["function_id"],
                "change_type": item["change_type"],
                "direct_callers": callers.get(item["function_id"], []),
            }
            for item in changed
        ],
    }


# =========================================================
# 6. PHASE 4 RUNNER
# =========================================================

def run_phase4(
    impact_report_path,
    inventory_path,
    output_path,
    repo_root,
    symbol_report_path=None,
    base_inventory_path=None
):

    impact_report_path = Path(impact_report_path)

    with impact_report_path.open(
        "r",
        encoding="utf-8-sig"
    ) as file:
        impact_report = json.load(file)

    canonical_ids, inventory_data = load_test_inventory(
        inventory_path
    )

    selected_tests, unmapped_tests = select_tests(
        impact_report,
        canonical_ids,
        repo_root
    )

    symbol_report = None
    base_ids = None

    if symbol_report_path:
        with Path(symbol_report_path).open("r", encoding="utf-8-sig") as file:
            symbol_report = json.load(file)

    if base_inventory_path:
        base_ids = set(load_test_inventory(base_inventory_path)[0])

    changed_tests, unmapped_changes = select_changed_tests(
        symbol_report,
        canonical_ids,
        base_ids
    )

    by_id = {test["test_id"]: test for test in selected_tests}

    for test_id, reason in changed_tests.items():

        if test_id in by_id:
            by_id[test_id]["reason_codes"].append(reason)
            continue

        selected_tests.append({
            "test_id": test_id,
            "test_name": test_id.split("::")[-1],
            "test_file": test_id.split("::", 1)[0],
            "distance": None,
            "reason_codes": [reason]
        })

    selected_tests.sort(key=lambda test: test["test_id"])

    selected_ids = {
        test["test_id"]
        for test in selected_tests
    }

    # Final safety validation:
    # Every selected ID must exist in M2's inventory.
    unknown_ids = selected_ids - set(canonical_ids)

    if unknown_ids:
        raise ValueError(
            f"Selected IDs not found in M2 inventory: "
            f"{sorted(unknown_ids)}"
        )

    analysis_complete = (
        impact_report.get("analysis_status") == "complete"
    )

    mapping_complete = not unmapped_tests and not unmapped_changes

    selection_status = (
        "complete"
        if analysis_complete and mapping_complete
        else "partial"
    )

    result = {
        "base_commit": impact_report.get("base_commit"),
        "head_commit": impact_report.get("head_commit"),

        "inventory_count": len(canonical_ids),
        # Same identity rule as M4: sorted IDs, LF separated, final newline.
        "inventory_sha256": hashlib.sha256(
            "".join(f"{i}\n" for i in sorted(canonical_ids)).encode("utf-8")
        ).hexdigest(),

        "selected_tests_count": len(selected_tests),
        "selected_tests": selected_tests,

        "unmapped_test_functions_count": len(unmapped_tests),
        "unmapped_test_functions": unmapped_tests,

        "analysis_status": impact_report.get(
            "analysis_status"
        ),

        "selection_status": selection_status,

        "unmapped_test_changes": unmapped_changes,
        "selection_explanation": explain_selection(
            impact_report,
            len(selected_tests),
            len(unmapped_tests) + len(unmapped_changes)
        ),

        "canonical_id_source": "M2_TEST_INVENTORY"
    }

    # Preserve inventory identity metadata when available.
    if isinstance(inventory_data, dict):

        for key in (
            "schema_version",
            "inventory_hash",
            "repository",
            "head_sha",
            "head_commit",
            "source_scope"
        ):
            if key in inventory_data:
                result[key] = inventory_data[key]

    output_path = Path(output_path)
    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output_path.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Phase 4 completed.")
    print(f"Inventory tests: {len(canonical_ids)}")
    print(f"Selected tests: {len(selected_tests)}")
    print(f"Unmapped test functions: {len(unmapped_tests)}")
    print(f"Selection status: {selection_status}")

    return result
