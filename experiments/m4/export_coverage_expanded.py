
import csv
import json
import re
from pathlib import Path
from coverage import CoverageData

RUN = Path("/out")
EXPORTS = RUN / "exports"
CANONICAL_IDS = Path("/m4/canonical-collected-tests.txt")
COLLECTED_IDS = RUN / "collected-test-ids.txt"

EXPORTS.mkdir(exist_ok=True)

canonical = CANONICAL_IDS.read_text(encoding="utf-8").splitlines()
collected = COLLECTED_IDS.read_text(encoding="utf-8").splitlines()

if sorted(canonical) != sorted(collected):
    raise SystemExit("ERROR: canonical and collected test inventories differ")
if len(canonical) != len(set(canonical)):
    raise SystemExit("ERROR: duplicate test IDs in canonical inventory")

data = CoverageData(basename=str(RUN / ".coverage"))
data.read()

measured_files = sorted(
    path for path in data.measured_files()
    if path.replace("\\", "/").endswith(".py")
    and (
        path.replace("\\", "/").startswith("src/black/")
        or path.replace("\\", "/").startswith("src/blackd/")
        or path.replace("\\", "/") == "action/main.py"
    )
)

coverage_by_test = {}
for test_id in canonical:
    data.set_query_contexts([re.escape(test_id)])
    coverage_by_test[test_id] = {}
    for source_file in measured_files:
        lines = sorted(data.lines(source_file) or [])
        if lines:
            coverage_by_test[test_id][source_file] = lines

with (EXPORTS / "per-test-line-coverage-expanded.csv").open(
    "w", newline="", encoding="utf-8"
) as handle:
    writer = csv.writer(handle)
    writer.writerow(["test_id", "source_file", "line_number"])
    for test_id in canonical:
        for source_file, lines in coverage_by_test[test_id].items():
            for line in lines:
                writer.writerow([test_id, source_file, line])

with (EXPORTS / "coverage-matrix-expanded.csv").open(
    "w", newline="", encoding="utf-8"
) as handle:
    writer = csv.writer(handle)
    writer.writerow(["test_id", *measured_files])
    for test_id in canonical:
        covered_files = coverage_by_test[test_id]
        writer.writerow([
            test_id,
            *[int(source_file in covered_files) for source_file in measured_files],
        ])

with (EXPORTS / "source-inventory-expanded.csv").open(
    "w", newline="", encoding="utf-8"
) as handle:
    writer = csv.writer(handle)
    writer.writerow(["source_file", "measured_in_coverage_data", "tests_with_coverage"])
    for source_file in measured_files:
        count = sum(
            source_file in coverage_by_test[test_id] for test_id in canonical
        )
        writer.writerow([source_file, True, count])

context_tests = {
    test_id for test_id in canonical if coverage_by_test[test_id]
}

summary = {
    "test_count": len(canonical),
    "measured_source_file_count": len(measured_files),
    "tests_with_recorded_source_line_coverage": len(context_tests),
    "tests_without_recorded_source_line_coverage": len(canonical) - len(context_tests),
    "pytest_phase_results": "unavailable: coverage-005 plugin finalization warning prevented test-results.json creation",
    "matrix_semantics": "1 means the test executed at least one measured line in the source file; 0 means no recorded line.",
}

(EXPORTS / "coverage-reconciliation-expanded.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)

print(json.dumps(summary, indent=2))
print(f"\nExported files to {EXPORTS}")
