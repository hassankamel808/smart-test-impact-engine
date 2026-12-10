import csv
from collections import defaultdict
from pathlib import Path

coverage_file = Path(
    "coverage-snapshots/black/"
    "0aa7ce6926f097d06e348edf89937d3f770b37f1/"
    "per-test-line-coverage.csv"
)

mapping = defaultdict(set)

with coverage_file.open(encoding="utf-8-sig", newline="") as file:
    for row in csv.DictReader(file):
        source = row["Source_File"].replace("\\", "/").removeprefix("./")

        if source.startswith("src/black/"):
            test_file = row["Test"].split("::", 1)[0]
            mapping[source].add(test_file)

for source in sorted(mapping):
    test_files = sorted(mapping[source])
    print(f"\n{source}")
    for test_file in test_files:
        print(f"  {test_file}")
    print(f"  Unique test files: {len(test_files)}")

print(f"\nTotal production files with recorded coverage: {len(mapping)}")
