import csv
import json
import re
from pathlib import Path

from coverage import Coverage
from coverage import CoverageData

RUN = Path("/out")
EXPORTS = RUN / "exports"
CANONICAL_IDS = Path("/m4/canonical-collected-tests.txt")
COLLECTED_IDS = RUN / "collected-test-ids.txt"

# Verify the canonical and actual test inventories match.
canonical = CANONICAL_IDS.read_text(encoding="utf-8").splitlines()
collected = COLLECTED_IDS.read_text(encoding="utf-8").splitlines()

if sorted(canonical) != sorted(collected):
    raise SystemExit("ERROR: canonical and collected test inventories differ")

if len(canonical) != len(set(canonical)):
    raise SystemExit("ERROR: duplicate test IDs in canonical inventory")

results = json.loads((RUN / "test-results.json").read_text(encoding="utf-8"))
test_results = results["tests"]

data = CoverageData(basename=str(RUN / ".coverage"))
data.read()

measured_files = sorted(
    path for path in data.measured_files()
    if path.replace("\\", "/").startswith("src/black/")
    and path.endswith(".py")
)

# Build test -> source file -> executed lines.
coverage_by_test = {}
for test_id in canonical:
    data.set_query_contexts([re.escape(test_id)])
    coverage_by_test[test_id] = {}
    for source_file in measured_files:
        lines = sorted(data.lines(source_file) or [])
        if lines:
            coverage_by_test[test_id][source_file] = lines

# 1. Long-form per-test, per-file, per-line coverage.
with (EXPORTS / "per-test-line-coverage.csv").open(
    "w", newline="", encoding="utf-8"
) as handle:
    writer = csv.writer(handle)
    writer.writerow(["test_id", "source_file", "line_number"])
    for test_id in canonical:
        for source_file, lines in coverage_by_test[test_id].items():
            for line in lines:
                writer.writerow([test_id, source_file, line])

# 2. Binary test x source-file matrix: 1 means at least one line was executed.
with (EXPORTS / "coverage-matrix.csv").open(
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

# 3. Source inventory and statement coverage statistics.
coverage = Coverage(
    data_file=str(RUN / ".coverage"),
    config_file="/app/pyproject.toml",
)
coverage.load()

with (EXPORTS / "source-inventory.csv").open(
    "w", newline="", encoding="utf-8"
) as handle:
    writer = csv.writer(handle)
    writer.writerow([
        "source_file",
        "measured_in_coverage_data",
        "executable_statements",
        "executed_statements",
        "missing_statements",
        "line_coverage_percent",
        "tests_with_coverage",
    ])

    for source_file in measured_files:
        _, statements, _, missing, _ = coverage.analysis2(source_file)
        total = len(statements)
        missing_count = len(missing)
        executed = total - missing_count
        percent = round(executed * 100 / total, 2) if total else None
        tests_with_coverage = sum(
            source_file in coverage_by_test[test_id] for test_id in canonical
        )
        writer.writerow([
            source_file,
            True,
            total,
            executed,
            missing_count,
            percent,
            tests_with_coverage,
        ])

# Reconciliation summary: keep every collected test, including skipped tests
# and tests with no recorded source-line context.
context_tests = {
    test_id for test_id in canonical if coverage_by_test[test_id]
}
phase_counts = {}
for test_id, phases in test_results.items():
    for phase, outcome in phases.items():
        phase_counts.setdefault(phase, {}).setdefault(outcome, 0)
        phase_counts[phase][outcome] += 1

summary = {
    "test_count": len(canonical),
    "measured_source_file_count": len(measured_files),
    "tests_with_recorded_source_line_coverage": len(context_tests),
    "tests_without_recorded_source_line_coverage": len(canonical) - len(context_tests),
    "pytest_exit_status": results["exit_status"],
    "phase_outcomes": phase_counts,
    "matrix_semantics": "1 means the test executed at least one measured line in the source file; 0 means no recorded line.",
}
(EXPORTS / "coverage-reconciliation.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)

print(json.dumps(summary, indent=2))
print(f"\nExported files to {EXPORTS}")
