# Member 4 — Docker Coverage Experiment Report

## 1. Purpose

The purpose of this experiment was to collect per-test coverage data for the
pinned Black benchmark so that Member 4 can evaluate coverage-based test
selection and provide reliable, reproducible data to the Smart Test Impact
Engine.

The experiment used the same pinned Black revision and Docker image as the
Member 2 benchmark. It did not rebuild or modify that image, change its digest,
or rerun the nine Member 2 benchmark runs.

## 2. Execution environment and provenance

- Repository: `psf/black`
- Revision: `0aa7ce6926f097d06e348edf89937d3f770b37f1`
- Docker image: `black-ref:0aa7ce6`
- Expected image ID:
  `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef`
- Image archive SHA-256:
  `c4616f494c46054a75b7e1b24fb58c17691b05107e0159db048e409a8714eab4`
- Base image:
  `python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`
- Python: 3.12
- pytest: 9.2.0
- coverage.py: 7.17.3

The canonical collected-test list contains 796 test IDs and was checked against
the Member 2 benchmark's collected-test list.

The M4 coverage runner uses the pinned image without pulling or rebuilding it.
The restricted execution configuration includes:

- No network access.
- Read-only container filesystem.
- Non-root execution (`10001:10001`).
- All Linux capabilities dropped.
- `no-new-privileges`.
- 2 GB memory limit.
- 2 CPU limit.
- Process limit of 512.
- A temporary writable `/tmp`.
- A dedicated output directory mounted at `/out`.

## 3. Original coverage experiment — coverage-004

The original experiment measured:

`src/black`

The full suite completed and produced coverage data and test-phase results.

### Results

| Measure | Result |
|---|---:|
| Collected tests | 796 |
| Passed tests | 793 |
| Skipped tests | 3 |
| Failed tests | 0 |
| Tests with recorded `src/black` line coverage | 730 |
| Tests without recorded `src/black` line coverage | 66 |
| Measured source files | 25 |
| Test-specific coverage contexts | 730 |

The 66 tests without recorded coverage consist of 63 passed tests and 3
skipped tests. This means no test-specific lines in the selected `src/black`
scope were recorded for those tests; it does not prove that the tests are
useless or irrelevant.

### Exported artifacts

Located under:

`experiments/m4/runs/coverage-004/exports/`

- `per-test-line-coverage.csv`
- `coverage-matrix.csv`
- `source-inventory.csv`
- `coverage-reconciliation.json`
- `tests-without-recorded-coverage.csv`

The per-test line-coverage export contains 675,326 records, excluding its
header. The coverage matrix contains 796 test rows, excluding its header.

This is the original `src/black` baseline and should be retained separately
from the expanded experiment.

## 4. Expanded coverage experiment — coverage-005

The expanded experiment used a separate coverage run and broadened the
measured source scope to:

- `src/black`
- `src/blackd`
- `src/_black_version.py`
- `action`

The expanded exporter includes measured files under `src/black/`,
`src/blackd/`, and `action/main.py`.

### Coverage data results

| Measure | Result |
|---|---:|
| Canonical collected tests | 796 |
| Measured source files | 28 |
| Tests with recorded source line coverage | 786 |
| Tests without recorded source line coverage | 10 |

Compared with coverage-004, the expanded scope recorded source coverage for
56 additional tests and reduced the number without recorded coverage from
66 to 10.

The source inventory recorded coverage for:

- `src/blackd/__init__.py`: 41 tests
- `src/blackd/client.py`: 12 tests
- `src/blackd/middlewares.py`: 41 tests
- `action/main.py`: 19 tests

The expanded run also produced:

- `per-test-line-coverage-expanded.csv`
- `coverage-matrix-expanded.csv`
- `source-inventory-expanded.csv`
- `coverage-reconciliation-expanded.json`

These files are located under:

`experiments/m4/runs/coverage-005/`

### Important finalization warning

The test execution progressed to 100%, with 3 skips, and the coverage data
was saved. However, pytest's plugin finalization raised this warning:

`CoverageWarning: Module src/_black_version.py was never imported. (module-not-imported)`

The warning occurred when the custom plugin called `self.cov.save()` during
`pytest_sessionfinish`.

The plugin writes `test-results.json` after saving coverage. Because the
coverage save raised the warning, `test-results.json` was not produced.

The expanded exporter was subsequently run successfully against the saved
`.coverage` data and the canonical collected-test list.

**Consequences:**

- The expanded coverage data and CSV exports are available.
- The 796 collected test IDs were reconciled against the canonical list.
- The expanded source-coverage counts are usable as captured coverage data.
- The expanded run does not have the plugin's formal test-phase results.
- Do not describe coverage-005 as a fully reconciled pytest-phase run.
- Do not infer exact pass/fail outcomes from the missing `test-results.json`.
- The warning indicates that `_black_version.py` was not imported during this
  run. Its inclusion in the configured source scope does not mean it was
  actually exercised.

The original coverage-004 run remains the complete phase-reconciled baseline.
Coverage-005 is a separate expanded-scope coverage experiment with an
explicit finalization limitation.

## 5. Tests without recorded coverage in coverage-005

The 10 tests without recorded source line coverage were investigated.

| Test | Explanation |
|---|---|
| `tests/test_black.py::test_docstring_with_custom_doctest_option` | Runs Black in a subprocess; child-process execution is not recorded in the parent process's test context. |
| `tests/test_black.py::BlackTestCase::test_find_pyproject_toml_no_common_parent` | Windows-specific branch; returns early on Linux. |
| `tests/test_black.py::BlackTestCase::test_find_user_pyproject_toml_windows` | Windows-specific branch; returns early on Linux. |
| `tests/test_black.py::BlackTestCase::test_normalize_path_ignore_windows_junctions_outside_of_root` | Windows-specific branch; returns early on Linux. |
| `tests/test_blackd.py::test_blackd_startup_on_windows_with_many_cpus` | Windows-specific startup test using a subprocess; child-process execution is not recorded in the parent process's test context. |
| `tests/test_docs.py::test_feature_lists_are_up_to_date` | Documentation consistency check; no measured application-source lines were recorded. |
| `tests/test_no_ipynb.py::test_ipynb_diff_with_no_change_single` | No-jupyter behavior test; no measured source lines were recorded. |
| `tests/test_no_ipynb.py::test_ipynb_diff_with_no_change_dir` | No-jupyter behavior test; no measured source lines were recorded. |
| `tests/test_tokenize.py::test_simple` | Exercises tokenizer code under `src/blib2to3`, which is outside the selected expanded source scope. |
| `tests/test_tokenize.py::test_fstring` | Exercises tokenizer code under `src/blib2to3`, which is outside the selected expanded source scope. |

These explanations describe why coverage was not recorded in the selected
scope or process. They should not be interpreted as proof that the tests
have no value.

## 6. Interpretation and limitations

1. Coverage-004 is the original complete, phase-reconciled `src/black`
   baseline.
2. Coverage-005 demonstrates the effect of expanding the measured scope to
   include Black daemon and action code.
3. The two experiments are separate datasets and must not be mixed when
   comparing test counts or coverage matrices.
4. A test with no recorded coverage in a selected scope is not automatically
   an irrelevant test. It may exercise excluded code, execute in a subprocess,
   or follow a platform-specific path.
5. Coverage data shows which measured lines were executed by tests. It does
   not establish that a test is safe to skip or that a selected test suite
   preserves all behavioral guarantees.
6. The expanded experiment's missing phase-results file must remain an
   explicit limitation in any downstream analysis.

## 7. Reproducibility files

The M4 scripts and canonical test list are:

- `experiments/m4/run_coverage.sh`
- `experiments/m4/coverage_plugin.py`
- `experiments/m4/coverage_plugin_expanded.py`
- `experiments/m4/export_coverage.py`
- `experiments/m4/export_coverage_expanded.py`
- `experiments/m4/canonical-collected-tests.txt`

The outputs of `coverage-001` and `coverage-002` are not kept in this
repository. The other run outputs are kept separately under:

- `experiments/m4/runs/coverage-003/`
- `experiments/m4/runs/coverage-004/`
- `experiments/m4/runs/coverage-005/`

## 8. Conclusion

The M4 Docker coverage-collection work produced a complete, phase-reconciled
baseline for `src/black` in coverage-004 and a successful expanded coverage
capture in coverage-005.

The expanded capture increased the number of tests with recorded source
coverage from 730 to 786. Its pytest plugin finalization warning prevented
the creation of formal phase-result metadata, so that limitation is retained
rather than presenting the expanded run as fully reconciled.

The resulting datasets provide a documented foundation for the next M4
activities: baseline-selector comparison, coverage-data reliability review,
and the assessment of whether supervised machine learning is justified.
