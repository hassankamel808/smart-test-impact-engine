
import ast
import json
import os
import subprocess
import sys

from pathlib import Path
from collections import defaultdict


IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "site-packages",
    "node_modules",
    "build",
    "dist",
    ".pytest_cache",
}


def is_test_file(file_path):
    parts = {part.lower() for part in file_path.parts}

    return (
        "tests" in parts
        or "test" in parts
        or file_path.name.startswith("test_")
        or file_path.name.endswith("_test.py")
    )


def get_python_files(repo_path):
    python_files = []

    for file_path in repo_path.rglob("*.py"):
        if any(part.lower() in IGNORED_DIRS for part in file_path.parts):
            continue

        if is_test_file(file_path):
            continue

        python_files.append(file_path)

    return python_files


class FunctionCollector(ast.NodeVisitor):
    def __init__(self):
        self.functions = []
        self.scope = []

    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node):
        self._collect_function(node)

    def visit_AsyncFunctionDef(self, node):
        self._collect_function(node)

    def _collect_function(self, node):
        qualified_name = "::".join(self.scope + [node.name])

        self.functions.append({
            "name": node.name,
            "qualified_name": qualified_name,
            "line_start": node.lineno,
            "line_end": node.end_lineno or node.lineno,
        })

        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()


def build_function_index(repo_path):
    function_index = {}

    for file_path in get_python_files(repo_path):
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source)

        except (SyntaxError, UnicodeDecodeError, OSError) as error:
            print(f"Skipping {file_path}: {error}")
            continue

        collector = FunctionCollector()
        collector.visit(tree)

        relative_path = file_path.relative_to(repo_path).as_posix()

        function_index[relative_path] = collector.functions

    return function_index


def run_full_test_suite(repo_path):
    coverage_file = repo_path / ".coverage"

    if coverage_file.exists():
        coverage_file.unlink()

    command = [
        sys.executable,
        "-m",
        "pytest",
        "--cov",
        "--cov-context=test",
        "--cov-report=",
    ]

    # Force Coverage.py to use CTracer instead of sys.monitoring.
    env = os.environ.copy()
    env["COVERAGE_CORE"] = "ctrace"

    print("\nRunning full test suite...")
    print("Coverage core: ctrace")

    result = subprocess.run(
        command,
        cwd=repo_path,
        env=env,
        check=False,
    )

    print(f"\nPytest exit code: {result.returncode}")

    if result.returncode != 0:
        raise RuntimeError(
            "Full Test Suite failed. "
            "Coverage data cannot be considered a valid Ground Truth."
        )

    if not coverage_file.exists():
        raise RuntimeError(
            "Coverage file was not generated. "
            "Check pytest-cov installation and configuration."
        )

    return coverage_file


def collect_coverage_data(repo_path, function_index):
    try:
        from coverage import CoverageData

    except ImportError:
        raise RuntimeError(
            "Coverage.py is missing. "
            "Run: python -m pip install coverage pytest-cov"
        )

    coverage_file = repo_path / ".coverage"

    data = CoverageData(basename=str(coverage_file))
    data.read()

    measured_files = data.measured_files()
    contexts = sorted(data.measured_contexts())

    if not measured_files:
        raise RuntimeError("No measured files found in Coverage data.")

    if not contexts:
        raise RuntimeError(
            "No test contexts found. "
            "Check the --cov-context=test configuration."
        )

    tests = defaultdict(set)

    for context in contexts:

        # Keep only actual test execution contexts.
        if not context.endswith("|run"):
            continue

        test_id = context.rsplit("|", 1)[0]

        data.set_query_contexts([context])

        for measured_file in measured_files:
            file_path = Path(measured_file).resolve()

            try:
                relative_path = file_path.relative_to(
                    repo_path.resolve()
                ).as_posix()

            except ValueError:
                continue

            functions = function_index.get(relative_path, [])

            if not functions:
                continue

            executed_lines = set(data.lines(measured_file) or [])

            for function in functions:
                function_lines = set(
                    range(
                        function["line_start"],
                        function["line_end"] + 1,
                    )
                )

                if executed_lines.intersection(function_lines):
                    function_id = (
                        f"{relative_path}::"
                        f"{function['qualified_name']}"
                    )

                    tests[test_id].add(function_id)

    # Remove context filtering.
    data.set_query_contexts(None)

    if not tests:
        raise RuntimeError(
            "No test coverage mappings were collected. "
            "Check whether pytest-cov recorded test contexts."
        )

    return [
        {
            "test_id": test_id,
            "covered_functions": sorted(functions),
        }
        for test_id, functions in sorted(tests.items())
    ]


def main():
    if len(sys.argv) < 2:
        print(
            "Usage: python collect_test_function_coverage.py <repo_path>"
        )
        sys.exit(1)

    repo_path = Path(sys.argv[1]).resolve()

    if not repo_path.is_dir():
        print(f"Repository not found: {repo_path}")
        sys.exit(1)

    print(f"Repository: {repo_path}")

    try:
        function_index = build_function_index(repo_path)

        indexed_count = sum(
            len(items) for items in function_index.values()
        )

        print(f"Indexed functions: {indexed_count}")

        if indexed_count == 0:
            raise RuntimeError("No project functions were indexed.")

        run_full_test_suite(repo_path)

        tests = collect_coverage_data(
            repo_path,
            function_index,
        )

        output = {
            "repository": str(repo_path),
            "tests_count": len(tests),
            "tests": tests,
        }

        output_path = repo_path / "test_function_coverage.json"

        output_path.write_text(
            json.dumps(output, indent=4),
            encoding="utf-8",
        )

        print(f"\nTests collected: {len(tests)}")
        print(f"Report saved to: {output_path}")

    except Exception as error:
        print(f"\nERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
