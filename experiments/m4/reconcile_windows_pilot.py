"""Rebuild exact selection and fallback artifacts from the Windows 619/74 export."""

import argparse
import csv
from pathlib import Path

from audit_docker_exports import FILES, path_selection, read_ids, require


def normalize(path):
    return path.replace("\\", "/").removeprefix("./")


def reconcile(snapshot, output):
    inventory = read_ids(snapshot / "collected-test-ids.txt")
    require(len(inventory) == 693, "Expected the Windows 693-node inventory")
    all_files = set()
    source_hits = {}
    other_files = {}
    count = 0
    with (snapshot / "per-test-line-coverage.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        require({"Source_File", "Test"} <= set(reader.fieldnames or []), "Unexpected Windows export headers")
        for row in reader:
            node, path = row["Test"], normalize(row["Source_File"])
            count += 1
            all_files.add(path)
            if node in inventory:
                mapping = source_hits if path.startswith("src/black/") else other_files
                mapping.setdefault(node, set()).add(path)

    require(count == 799_808 and len(all_files) == 46, "Line export identity differs from the reviewed submission")
    missing = inventory - source_hits.keys()
    require(len(source_hits) == 619 and len(missing) == 74, "Expected the Windows 619/74 mapping")
    output.mkdir()
    with (output / "fallback.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["test_id", "status", "other_recorded_paths", "fallback_reason"])
        for node in sorted(missing):
            observed = other_files.get(node, set())
            first_party = any(path.startswith("src/") or path == "action/main.py" for path in observed)
            status = ("other first-party footprint" if first_party else
                      "out-of-scope footprint" if observed else "no attributable recorded footprint")
            writer.writerow([node, status, "|".join(sorted(observed)), "no src/black footprint in pilot"])

    with (output / "selected-tests.csv").open("w", encoding="utf-8", newline="") as details, (
        output / "comparison.csv"
    ).open("w", encoding="utf-8", newline="") as summary:
        exact, counts = csv.writer(details), csv.writer(summary)
        exact.writerow(["changed_file_scenario", "selector", "test_id", "reason"])
        counts.writerow(["changed_file_scenario", "selector", "inventory_count", "selected_count", "reduction_fraction"])
        for filename in FILES:
            changed = f"src/black/{filename}"
            direct = {node for node, paths in source_hits.items() if changed in paths}
            if filename == "mode.py":
                require(len(direct) == 468, "mode.py does not match the reviewed demo")
            path_ids, path_fallback = path_selection((changed,), inventory)
            methods = {
                "path": (path_ids, path_fallback or "matching test module"),
                "coverage-only": (direct, "direct file coverage"),
                "coverage-conservative": (direct | missing if direct else inventory,
                                          "direct file coverage" if direct else "unmapped changed file"),
            }
            for selector, (nodes, default_reason) in methods.items():
                counts.writerow([changed, selector, len(inventory), len(nodes),
                                 f"{1 - len(nodes) / len(inventory):.6f}"])
                for node in sorted(nodes):
                    reason = default_reason
                    if selector == "coverage-conservative" and direct and node in missing:
                        reason = "no src/black footprint in pilot"
                    exact.writerow([changed, selector, node, reason])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_directory", type=Path)
    parser.add_argument("new_output_directory", type=Path)
    args = parser.parse_args()
    reconcile(args.snapshot_directory, args.new_output_directory)


if __name__ == "__main__":
    main()
