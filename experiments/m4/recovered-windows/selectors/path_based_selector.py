import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAPPING_FILE = ROOT / "selectors" / "path_test_map.json"
INVENTORY_FILE = (
    ROOT / "coverage-snapshots" / "black"
    / "0aa7ce6926f097d06e348edf89937d3f770b37f1"
    / "collected-test-ids.txt"
)
OUTPUT_FILE = ROOT / "path-selected-tests.txt"


def normalize_path(path):
    return str(path).replace("\\", "/").removeprefix("./")


def select_tests(changed_files):
    with MAPPING_FILE.open(encoding="utf-8-sig") as file:
        mapping = json.load(file)

    with INVENTORY_FILE.open(encoding="utf-8-sig") as file:
        all_tests = {line.strip() for line in file if line.strip()}

    selected = set()
    reason = None

    if not changed_files:
        reason = "No changed files were provided."

    for changed_file in changed_files:
        changed_file = normalize_path(changed_file)

        if changed_file not in mapping:
            reason = f"No mapping exists for {changed_file}"
            break

        for test_file in mapping[changed_file]:
            matching = {
                test for test in all_tests
                if test.startswith(normalize_path(test_file) + "::")
            }

            if not matching:
                reason = f"No collected tests found for {test_file}"
                break

            selected.update(matching)

        if reason:
            break

    if reason:
        selected = all_tests
        print("FULL-SUITE FALLBACK ACTIVATED")
        print("Reason:", reason)
    else:
        print("PATH-BASED SELECTION SUCCESSFUL")

    selected = sorted(selected)
    OUTPUT_FILE.write_text(
        "\n".join(selected) + "\n",
        encoding="utf-8"
    )

    print("Changed files:", len(changed_files))
    print("Selected tests:", len(selected))
    print("Output file:", OUTPUT_FILE)

    print("\nFirst 10 selected tests:")
    for test in selected[:10]:
        print(test)

    return selected


if __name__ == "__main__":
    select_tests(sys.argv[1:])
