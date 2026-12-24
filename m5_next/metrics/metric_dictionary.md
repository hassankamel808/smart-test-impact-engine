# Metric dictionary and edge-case rules (version 1.1.0, DRAFT for leader review)

Reference implementation: `metrics/stie_metrics.py` (v1.1.0; unit & regression tests in `metrics/tests/test_stie_metrics.py`).
The code is the source of truth for the arithmetic; this file is the source of truth for the meaning.

## Changes in v1.1.0 (addressing P1.1 audit findings)
- Added `duration_weighted_reduction` (computed from `reference.test_durations_s` when present for every universe test; else `N/A`).
- Added separately reported relative time saved: `selected_run_relative_time_saved` and `end_to_end_relative_time_saved`.
- Added D4 overhead fields: `storage_bytes`, `db_size_bytes`, `rerun_cost_s`, `worker_seconds` (reported or `N/A` with reason).
- Added paired end-to-end comparisons (`end_to_end_speedup_ratio_median`, `end_to_end_speedup_ratio_ci95`, `end_to_end_relative_time_saved_diff_median`, `duration_weighted_reduction_diff_median`, `selected_run_relative_time_saved_diff_median`).
- Replaced silent deduplication with explicit reporting of duplicate selected IDs (`duplicate_selected_ids_count`, `duplicate_selected_ids`), duplicate labels (`duplicate_labels_count`, `duplicate_labels`), duplicate reference node IDs (`reference_duplicate_ids_count`), and duplicate JSON object keys (`duplicate_json_keys_count`). Passing `--strict-duplicates` raises an error instead of deduplicating.
- Preserved JUnit `<error>` (`"error"`) and `<failure>` (`"failed"`) as distinct outcomes in `stage_d_to_eval_input.py` and `stage_d_reconcile.py` (`classify_testcase`). Added `reference_failed`, `reference_error`, `reference_skipped`, and `reference_missing` breakdown columns.

## 1. Conventions
- **Revision**: one change to evaluate, identified by `revision_id` with `base_sha` and `head_sha`. All arms are compared on the same revisions, test phase, universe and environment.
- **Reference run**: the full-suite run of that revision in the canonical environment. It gives every test's outcome and the full-suite time.
- **Universe U (selectable tests)**: reference tests whose outcome is `passed` or `failed`, minus tests excluded by an explicit policy (`excluded_ids`). Skipped, `error` and `missing` tests are not selectable.
- **Selected set S**: the arm's selected IDs intersected with U. IDs not in the reference suite, and IDs that are in it but not selectable, are counted separately and never count as selected.
- **Labels F**: fault-revealing tests of the revision (validated canonical oracle: fails consistently on base+head-test overlay, passes consistently on fixed head). Only labels inside U enter any recall denominator.
- **Arms**: A coverage only, fallback off (shadow); B coverage only, fallback on; C coverage + static, fallback off (shadow); D coverage + static, fallback on. A and C are offline ablations and never enforce a skip.
- **N/A**: a metric whose denominator is zero or whose input is missing is written `N/A` with a reason (column `na_reasons`). It is never reported as 0% or 100%.

## 2. Metrics (per revision and arm unless stated)
| ID | Metric | Definition | Unit | N/A when |
|---|---|---|---|---|
| M01 | `universe_size` | \|U\| | tests | U is empty (row not computed) |
| M02 | `selected_count` | \|S\| | tests | - |
| M03 | `test_reduction` | `1 - |S| / |U|` | ratio | U is empty. Empty S gives 1.0, flagged `empty_selection` |
| M03b | `duration_weighted_reduction` | `1 - sum(d[t] for t in S) / sum(d[t] for t in U)` | ratio | `reference.test_durations_s` absent, incomplete for U, or sums to 0 |
| M04 | `test_level_recall` | `|S ∩ F| / |F|` | ratio | labels missing, or F empty |
| M04b | `test_level_recall_within_inventory` | `|S ∩ F| / |F ∩ inventory|` (labels outside inventory STILL count as misses in M04) | ratio | arm gives no `inventory` or every label is outside it |
| M05 | `change_level_detected` | 1 if `S ∩ F` non-empty else 0; aggregate = Wilson 95% CI | binary / ratio | labels missing, or F empty |
| M06 | `selected_run_speedup` | `T_full / T_selected_exec` | ratio | no full-suite time, empty selection, or zero/missing execution time |
| M06b | `selected_run_relative_time_saved` | `(T_full - T_selected_exec) / T_full` | ratio | same as M06 |
| M07 | `end_to_end_speedup` | `T_full / (analysis + execution + setup + (cov_collect + cov_export) / amortization_runs)` | ratio | any component missing (explicit 0 allowed) or no full-suite time |
| M07b | `end_to_end_relative_time_saved` | `(T_full - T_e2e) / T_full` | ratio | same as M07 |
| M08 | `coverage_collection_overhead_ratio` | `T_full_with_coverage / T_full` | ratio | either time missing |
| M09 | `selector_analysis_s` | analysis duration of the arm | seconds | not measured |
| M10 | `selected_execution_s` | duration of running S (`execution_source`: measured/estimated) | seconds | not measured |
| M11 | `fallback_triggered`, `fallback_tier`, `fallback_rate` | triggered / revisions (enforced arms only) | ratio | shadow arm (rate) or not recorded |
| M12 | `misses` | `F - S`, listed individually in `misses_prefill.csv` | tests | labels missing or F empty |
| M13 | `unstable_tests_in_universe` | canonical unstable tests inside U | tests | list not supplied |
| M14 | `missing_footprint_or_unknown_evidence` | tests of U with no footprint or unknown evidence | tests | neither list supplied |
| M15 | integrity & duplicate counters | `selected_not_in_reference`, `selected_not_selectable`, `labels_outside_universe`, `reference_failed/error/skipped/missing`, `duplicate_selected_ids_count`, `duplicate_labels_count`, `reference_duplicate_ids_count` | tests | - |
| M16 | `storage_bytes`, `db_size_bytes`, `rerun_cost_s`, `worker_seconds` | `storage_bytes` = total persisted snapshot artifact size; `db_size_bytes` = coverage database file size (`raw-coverage.sqlite`); `rerun_cost_s` = extra execution wall-seconds spent on fallback escalation reruns, flaky-test retries, or post-miss full-suite reruns (0 only if explicitly measured as zero, else `N/A`); `worker_seconds` = total worker-time across parallel workers (`N/A` if unmeasured). Always keep single-run per-fix Docker timings separate from repeated canonical-host timing experiments. | bytes / seconds | not supplied / not measured |

**Keep separate, never merge:** selected-run vs end-to-end speedup AND relative time saved; JUnit `<failure>` vs `<error>`; coverage-collection overhead vs selector analysis overhead.

## 3. Input (`stie-eval-input/1.0.0` or `1.1.0`)
`revisions[]`: `revision_id`, `base_sha`, `head_sha`, `changed_source[]`, `excluded_ids[]`, `labels[]` or `null`, `unstable_in_universe[]` or `null`,
`reference`: `{complete, tests {id: passed|failed|skipped|error|missing}, test_durations_s {id: float} (optional), duplicate_test_ids[] (optional), full_suite_s, full_suite_with_coverage_s}`,
`arms`: `{name: {inventory[], complete, mode, selected[], analysis_s, execution_s, execution_source, setup_s, coverage_collection_s, coverage_export_s, storage_bytes, db_size_bytes, rerun_cost_s, worker_seconds, amortization_runs, fallback_enabled, fallback_triggered, fallback_tier, fallback_would_trigger, no_footprint[], unknown_evidence[]}}`.

## 4. Outputs
`integrated_metrics.csv`, `arm_summary.csv`, `paired_comparisons.csv`, `misses_prefill.csv`, `metrics_run.json` (tool version, command, input SHA-256, duplicate JSON key count, bootstrap seed/reps).
