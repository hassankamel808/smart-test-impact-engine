import csv
from collections import defaultdict
from pathlib import Path

coverage_file = Path(
    "coverage-snapshots/black/"
    "0aa7ce6926f097d06e348edf89937d3f770b37f1/"
    "per-test-line-coverage.csv"
)

targets = [
    "src/black/ranges.py",
    "src/black/schema.py",
    "src/black/trans.py",
    "src/black/handle_ipynb_magics.py",
    "src/black/concurrency.py",
    "src/black/mode.py",
    "src/black/lines.py",
    "src/black/brackets.py",
    "src/black/comments.py",
    "src/black/parsing.py",
    "src/black/strings.py",
]

mapping = defaultdict(set)

with coverage_file.open(encoding="utf-8-sig", newline="") as file:
    for row in csv.DictReader(file):
        source = row["Source_File"].replace("\\", "/").removeprefix("./")
        if source in targets:
            test_file = row["Test"].split("::", 1)[0]
            mapping[source].add(test_file)

for source in targets:
    test_files = sorted(mapping[source])
    print(f"\n{source}")
    if test_files:
        for test_file in test_files:
            print(f"  {test_file}")
        print(f"  Unique test files: {len(test_files)}")
    else:
        print("  NO TEST FILES FOUND")
