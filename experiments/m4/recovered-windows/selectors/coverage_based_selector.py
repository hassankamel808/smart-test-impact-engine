
import csv
import sys
from pathlib import Path


# Project folder: D:\black
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Allow Python to find snapshot_store.py in the project folder
sys.path.insert(0, str(PROJECT_ROOT))

from snapshot_store import get_snapshot


REPOSITORY = "psf/black"
COMMIT_SHA = "0aa7ce6926f097d06e348edf89937d3f770b37f1"

STORE_ROOT = PROJECT_ROOT / "coverage-snapshots"


def normalize_path(path):
    """Make file paths consistent."""
    return path.replace("\\", "/").removeprefix("./")


def main():
    # Read changed source files from the command line
    changed_files = {
        normalize_path(path) for path in sys.argv[1:]
    }

    # Retrieve the historical coverage snapshot
    snapshot_dir, manifest = get_snapshot(
        REPOSITORY,
        COMMIT_SHA,
        STORE_ROOT
    )

    # Read all collected test IDs
    inventory_file = snapshot_dir / "collected-test-ids.txt"

    if not inventory_file.exists():
        print("ERROR: Test inventory file was not found.")
        return

    all_tests = set(
        inventory_file.read_text(encoding="utf-8").splitlines()
    )

    # No changed files means run the full test suite
    if not changed_files:
        selected_tests = all_tests
        print("FULL-SUITE FALLBACK: No changed files provided.")

    else:
        selected_tests = set()
        found_files = set()

        coverage_file = snapshot_dir / "per-test-line-coverage.csv"

        if not coverage_file.exists():
            print("ERROR: Coverage file was not found.")
            return

        # Read historical per-test coverage
        with coverage_file.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            reader = csv.DictReader(file)

            required_columns = {"Source_File", "Test"}

            if not required_columns.issubset(reader.fieldnames or []):
                print("ERROR: Coverage CSV has an invalid format.")
                return

            for row in reader:
                source_file = normalize_path(row["Source_File"])
                test_id = row["Test"]

                if source_file in changed_files:
                    selected_tests.add(test_id)
                    found_files.add(source_file)

        # Identify changed files with no historical coverage records
        missing_files = changed_files - found_files

        # Remove any test IDs that are not in the collected inventory
        selected_tests = selected_tests.intersection(all_tests)

        # If coverage is missing or no tests were selected, run everything
        if missing_files or not selected_tests:
            selected_tests = all_tests

            print("FULL-SUITE FALLBACK ACTIVATED")

            if missing_files:
                print("Files without coverage records:")
                for path in sorted(missing_files):
                    print(f" - {path}")

        else:
            print("COVERAGE-BASED SELECTION SUCCESSFUL")

    # Sort selected tests for consistent output
    selected_tests = sorted(selected_tests)

    # Save the selected test IDs
    output_file = PROJECT_ROOT / "coverage-selected-tests.txt"

    output_file.write_text(
        "\n".join(selected_tests) + "\n",
        encoding="utf-8"
    )

    # Display results
    print(f"\nChanged files: {len(changed_files)}")
    print(f"Total available tests: {len(all_tests)}")
    print(f"Selected tests: {len(selected_tests)}")

    if all_tests:
        reduction = (
            (len(all_tests) - len(selected_tests))
            / len(all_tests)
        ) * 100

        print(f"Selection reduction: {reduction:.2f}%")

    print(f"Output file: {output_file}")

    print("\nFirst 10 selected tests:")
    for test in selected_tests[:10]:
        print(test)


if __name__ == "__main__":
    main()
