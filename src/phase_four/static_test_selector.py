
import json
import argparse

from pathlib import Path

def is_test_function(function):
    function_name = function.get("name", "")
    file_path = Path(
        function.get("file", "").replace("\\", "/")
    )

    return (
        function_name.startswith("test_")
        and "tests" in file_path.parts
    )


def select_tests(impact_report):
    """
    Extract affected pytest test cases from the impact report.
    """

    affected_functions = impact_report.get("affected_functions", [])

    selected_tests = []
    seen_tests = set()

    for function in affected_functions:

        if not is_test_function(function):
            continue

        test_id = function.get("function_id")
        test_file = function.get("file")
        test_name = function.get("name")

        if not test_id or not test_file:
            continue

        if test_id in seen_tests:
            continue

        seen_tests.add(test_id)

        selected_tests.append({
            "test_id": test_id,
            "test_name": test_name,
            "test_file": test_file,
            "distance": function.get("distance"),
            "reason": "STATIC_DEPENDENCY"
        })

    return selected_tests



def run_phase4(impact_report_path, output_path):

    impact_report_path = Path(impact_report_path)

    with impact_report_path.open(
        "r",
        encoding="utf-8"
    ) as file:
        impact_report = json.load(file)

    selected_tests = select_tests(impact_report)

    result = {
        "base_commit": impact_report.get("base_commit"),
        "head_commit": impact_report.get("head_commit"),
        "selected_tests_count": len(selected_tests),
        "selected_tests": selected_tests,
        "selection_status": (
            "partial"
            if impact_report.get("analysis_status") != "complete"
            else "complete"
        )
    }

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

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
    print(f"Selected tests: {len(selected_tests)}")

    return result
