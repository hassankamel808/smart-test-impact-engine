# Member 4: baselines, coverage and ML

This folder holds M4's coverage snapshots, test selections, baselines and overhead evidence for the pinned `psf/black` benchmark. This page says what is current, what is kept only as earlier evidence, and where to start.

## Start here

| To find | Open |
| --- | --- |
| The full M4 report | [research/member-4-baselines-ml.md](../../research/member-4-baselines-ml.md) |
| Function-level selections for the five fixes (input to M3) | [dynamic-selection/](dynamic-selection/README.md) |
| Fix and parent SHAs, and the path, Coverage.py and testmon baselines (for M5) | [stage-d-handoff/](stage-d-handoff/README.md) |
| Commands, exit codes and expected results | [REPRODUCIBILITY.md](REPRODUCIBILITY.md) |
| Answers to the leader's reviews | [REVIEW-RESPONSE.md](REVIEW-RESPONSE.md) |
| Snapshot approval status | [decisions/m4-snapshot-approval.md](../../decisions/m4-snapshot-approval.md) |

## Current evidence

| Path | Contents |
| --- | --- |
| [revision-data/](revision-data/) | The five parent-revision snapshots, plus inventories, head full-suite results, testmon runs, image IDs, logs and `SHA256SUMS` |
| [dynamic-selection/](dynamic-selection/) | Selection, trace and provenance file for each fix, with their schemas |
| [stage-d-handoff/](stage-d-handoff/) | `fix_shas.csv` and the baseline selections |
| [canonical-coverage-snapshot/](canonical-coverage-snapshot/) | The approved-scope snapshot at `0aa7ce69`. Its companions are [canonical-environment-manifest.json](canonical-environment-manifest.json), [canonical-mapping-status.csv](canonical-mapping-status.csv), [canonical-mode-selected-tests.csv](canonical-mode-selected-tests.csv) and [canonical-collected-tests.txt](canonical-collected-tests.txt) |
| [overhead-evidence/](overhead-evidence/) | Three repeated timing runs at `0aa7ce69`, analysed in [coverage-overhead-analysis.md](coverage-overhead-analysis.md) |
| [testmon-repeats/](testmon-repeats/README.md) | Repeat testmon runs, for selection stability only |
| [head-verification/](head-verification/README.md) | Checks of the code from a clean clone, and image lineage |
| [integration-demo/](integration-demo/README.md) | M4 output run through M3's earlier `member_3` code |
| [shared-data-inventory.csv](shared-data-inventory.csv) | Test stability at `0aa7ce69` only, not the five-fix dataset |

## Scripts

| Task | Files |
| --- | --- |
| Collect a snapshot | [run_snapshot.sh](run_snapshot.sh), [collect_snapshot.py](collect_snapshot.py), [coverage_plugin.py](coverage_plugin.py) |
| Validate and store snapshots | [validate_snapshot.py](validate_snapshot.py), [snapshot_store.py](snapshot_store.py), [coverage-snapshot-schema.json](coverage-snapshot-schema.json) |
| Build images and data for the five fixes | [revision-pipeline/](revision-pipeline/README.md), [testmon/](testmon/) |
| Map tests to code and define the fallback set | [mapping.py](mapping.py) |
| Select tests and validate the result | [dynamic_selection.py](dynamic_selection.py), [validate_dynamic_selection.py](validate_dynamic_selection.py) |
| Export for other members | [build_stage_d_handoff.py](build_stage_d_handoff.py), [export_for_hybrid.py](export_for_hybrid.py) |
| Measure overhead | [measure_overhead.py](measure_overhead.py), [summarize_overhead.py](summarize_overhead.py) |
| Audit and verify | [audit_canonical_snapshot.py](audit_canonical_snapshot.py), [audit_docker_exports.py](audit_docker_exports.py), [verify_head.sh](verify_head.sh) |
| Tests | [snapshot-contract-tests/](snapshot-contract-tests/), [dynamic-selection-tests/](dynamic-selection-tests/) |

## Policies and notes

- [SNAPSHOT-VALIDITY-POLICY.md](SNAPSHOT-VALIDITY-POLICY.md): when a snapshot may be used
- [production-source-scope.md](production-source-scope.md): which source files are measured
- [testmon-benchmark.md](testmon-benchmark.md): testmon version and method
- [m5-revision-candidates.md](m5-revision-candidates.md): how the fixes were proposed to M5
- [ml-go-no-go.md](ml-go-no-go.md): why no model is trained in this phase
- [competitor-evidence-summary.md](competitor-evidence-summary.md): public evidence on similar tools

## Earlier evidence: do not use for new results

These files are kept for traceability. Don't mix their numbers with the current evidence.

| Path | Status |
| --- | --- |
| [runs/coverage-003/](runs/coverage-003/) | One-test run, not a full collection |
| [runs/coverage-004/](runs/coverage-004/) | Superseded: measured `src/black` only. Still read by `audit_docker_exports.py` |
| [runs/coverage-005/](runs/coverage-005/) | Superseded: wider scope, but no phase results. Still read by `audit_docker_exports.py` |
| [DOCKER-EXPERIMENT-REPORT.md](DOCKER-EXPERIMENT-REPORT.md), [coverage-mapping-audit.md](coverage-mapping-audit.md) | Reports on those runs |
| [baseline-comparison.csv](baseline-comparison.csv), [baseline-selected-tests.csv](baseline-selected-tests.csv) | Diagnostic selections, not the five-fix baselines |
| [run_coverage.sh](run_coverage.sh), [coverage_plugin_expanded.py](coverage_plugin_expanded.py), [export_coverage.py](export_coverage.py), [export_coverage_expanded.py](export_coverage_expanded.py) | Scripts from the earlier experiments |
| [reconcile_windows_pilot.py](reconcile_windows_pilot.py) | For the Windows pilot, which is not used. The Windows prototypes are in the Git tag `archive/recover-windows-m4` |

## Before changing anything

- Keep the five parent snapshots and `stage-d-handoff/fix_shas.csv` unchanged. A new collection gets a new snapshot ID and needs its own approval.
- Keep file paths stable. M3's integration and the scripts here read them directly.
