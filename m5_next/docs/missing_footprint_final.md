# Missing-footprint analysis - final (deliverable 5)

Pinned commit `0aa7ce6926f097d06e348edf89937d3f770b37f1`; 796 collected tests. Status: Windows analysis final; **superseded as primary evidence by M4's canonical snapshot (see the update at the end)**.

## Result
| Item | Value |
|---|---|
| Tests without a footprint under `--cov=black` | 80 (716 of 796 mapped) |
| Of these: skipped / passing | 16 / 64 |
| Mapped with `--cov=src` | 755 of 796 (94.9%) |
| Still without a footprint after widening | 41 (16 skipped + 25 passing) |

## Classification of the 80
| Code | Meaning | Tests |
|---|---|---|
| S0 | skipped (6 signal handlers, 5 symlink privilege, 3 no target version above the runtime, 2 no_jupyter) | 16 |
| R1 | footprint appears once blackd and blib2to3 are measured (37 blackd, 2 tokenize) | 39 |
| R2 | child process | 2 |
| R3 | tests code outside `src` (GitHub Action scripts: test_action 11, test_github_action 8) | 19 |
| R4 | unexplained | 4 |

## Why the 37 blackd tests had no black footprint
Confirmed from the source (`src/blackd/__init__.py`): lines 122-123 define `executor()` as `ProcessPoolExecutor(max_workers=DEFAULT_WORKERS)`, and lines 231-232 and 246-247 call `loop.run_in_executor(executor, ...)`, one of them with `partial(black.format_file_contents, ...)`. Black's code runs in worker processes, so per-test coverage in the parent process never sees it.
**Consequence for selection:** these tests depend on `src/black` but a coverage selector cannot see the dependency. They need an always-run rule or a static dependency rule.

## Policy (missing coverage is never evidence that a test is safe to skip)
| Policy | Tests |
|---|---|
| always-run until a static rule exists (blackd, R1) | 37 |
| always-run (action, R3; or path rule once approved) | 19 |
| always-run (child process, R2) | 2 |
| always-run (unexplained, R4; unresolved) | 4 |
| select by coverage after the scope is widened (tokenize, R1) | 2 |
| excluded in this environment; recheck in the canonical environment (S0) | 16 |

Always-run total: **62 tests (7.8% of 796)**.

## Remaining unknowns and fallback
1. R4 causes are not established (list in `production_scope_recommendation.md`). Fallback: always-run.
2. Tests with partial footprints because of process pools are not quantified. Fallback: treat blackd and multi-file formatting tests as always-run.
3. test_github_action.py was classified from its imports only.
4. The skip counts are for Windows with Python 3.15.2; the canonical Linux environment skips 3 (M2).

## Provenance
- Scripts: `missing_footprint.py` (1.0.0 + R5 rule), `footprint2.py`, `missing_footprint_finalize.py` (policy). Inputs: `artifacts/footprint.json`, `artifacts/footprint_expanded.json`, `artifacts/collected.txt`, `artifacts/timing/serial-1.xml`, `skip_run.log`.
- Coverage runs: `COVERAGE_CORE=ctrace`, `--cov=black` (original) and `--cov=src` (widened), `--cov-context=test`, `-p no:xdist`.
- Result files: `missing_footprint_report.md`, `missing_footprint_tests.csv`, `missing_footprint_classification_final.csv`.

## Update 2026-12-12: reconciliation with M4's canonical snapshot
M4's per-test mapping (Linux, Python 3.12.16, scope `src` + `action/main.py`) has 788 of 796 tests mapped and 8 not. Against it:
- The four R4 tests are explained: `test_bpo_33660_workaround` and `test_find_user_pyproject_toml_linux` are mapped on Linux (their missing footprint was a Windows effect); `test_find_user_pyproject_toml_windows` (Windows branch) and `test_feature_lists_are_up_to_date` (documentation check) are among M4's 8.
- Both R2 tests are among M4's 8.
- The 19 action tests are mapped to `action/main.py`; the 2 tokenize tests are mapped to `src/blib2to3/pgen2/tokenize.py`.
- The 37 blackd tests are mapped but only to `src/blackd` files: the blackd risk remains (see `production_scope_recommendation.md`).
- The proposed 62-test always-run set is **withdrawn**; the canonical fallback set is M4's 8 tests. The 16 Windows skips are environment effects (3 skips canonically).
Open: blackd treatment (L-6), tests added by a fix (L-9).
