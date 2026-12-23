# Metric dictionary and edge-case rules (version 1.0.0, DRAFT for leader review)

Reference implementation: `metrics/stie_metrics.py` (21 tests in `metrics/tests/`). The code is the source of truth for the arithmetic; this file is the source of truth for the meaning.

## 1. Conventions
- **Revision**: one change to evaluate, identified by `revision_id` with `base_sha` and `head_sha`. All arms are compared on the same revisions, test phase, universe and environment.
- **Reference run**: the full-suite run of that revision in the canonical environment. It gives every test's outcome and the full-suite time.
- **Universe U (selectable tests)**: reference tests whose outcome is `passed` or `failed`, minus tests excluded by an explicit policy (`excluded_ids`). Skipped, `error` and `missing` tests are not selectable. *Editorial decision:* skipped tests are outside U because a skipped test cannot reveal a fault in that environment.
- **Selected set S**: the arm's selected IDs intersected with U. IDs not in the reference suite, and IDs that are in it but not selectable, are counted separately and never count as selected.
- **Labels F**: fault-revealing tests of the revision (fail on the buggy tree, pass on the fixed tree). Only labels inside U enter any recall denominator.
- **Arms** (from the leader): A coverage only, fallback off (shadow); B coverage only, fallback on; C coverage + static, fallback off (shadow); D coverage + static, fallback on. A and C are offline ablations and never enforce a skip.
- **N/A**: a metric whose denominator is zero or whose input is missing is written `N/A` with a reason (column `na_reasons`). It is never 0% or 100%.

## 2. Metrics (per revision and arm unless stated)
| ID | Metric | Definition | N/A when |
|---|---|---|---|
| M01 | universe_size | \|U\| | U is empty (row not computed) |
| M02 | selected_count | \|S\| | - |
| M03 | test_reduction | 1 - \|S\| / \|U\| | U is empty. An empty S gives 1.0 and is flagged `empty_selection` |
| M04 | test_level_recall | \|S ∩ F\| / \|F\|, counting fault-revealing change/test pairs | labels missing, or F empty |
| M05 | change_level_detected | 1 if S ∩ F is not empty, else 0. Aggregate = changes detected / changes with at least one label | labels missing, or F empty |
| M06 | selected_run_speedup | full-suite time / selected-test execution time | no full-suite time, empty selection, zero or missing execution time |
| M07 | end_to_end_speedup | full-suite time / (analysis + execution + setup + (coverage collection + coverage export) / amortization_runs) | any component missing (an explicit 0 is allowed), no full-suite time |
| M08 | coverage_collection_overhead_ratio | full-suite time with coverage / full-suite time without coverage | either time missing |
| M09 | selector_analysis_s | analysis duration of the arm | not measured |
| M10 | selected_execution_s | duration of running S (`execution_source` says measured or estimated) | not measured |
| M11 | fallback_triggered, fallback_tier; aggregate fallback_rate | triggered / revisions, for enforced arms only. Shadow arms report `fallback_would_trigger` when known | shadow arm (rate), not recorded |
| M12 | misses | F - S, **listed one by one** in `misses_prefill.csv` with cause (`misses_by_cause` counts them; unreviewed misses stay visible as `unreviewed`) | labels missing or F empty |
| M13 | unstable_tests_in_universe | unstable tests (from the canonical repeat data) inside U | list not supplied |
| M14 | missing_footprint_or_unknown_evidence | tests of U with no footprint or with unknown selector evidence | neither list supplied |
| M04b | labels_outside_selector_inventory; test_level_recall_within_inventory | labels that are not in the arm's inventory (for example a test added by the fix, absent from a snapshot taken earlier) are **still misses** in M04; M04b reports how many there are and the recall without them | arm gives no `inventory` / every label is outside it |
| M15 | integrity counters | selected_not_in_reference, selected_not_selectable, labels_outside_universe, reference_error_or_missing | - |

**Keep separate, never merge:** selected-run speedup (M06) and end-to-end speedup (M07); coverage collection (M08), export, analysis, execution and end-to-end time. M07 states its amortization assumption in `e2e_amortization_runs` (1 = no amortization, the conservative default). The coverage-collection overhead measured locally (3.17x) is **not** the hybrid selector's overhead.

## 3. Edge cases and decisions
| Situation | Rule |
|---|---|
| Reference run incomplete (infrastructure error, missing outcomes) | Revision not computed (`not_computed_reference_incomplete`). A missing attempt is never treated as a pass. |
| Arm analysis incomplete | Arm row not computed (`not_computed_arm_incomplete`); its partial selection is not used. |
| U empty | Not computed (`not_computed_no_universe`). |
| Skipped / excluded / `error` / `missing` tests | Not selectable. A selected ID that is skipped is counted in `selected_not_selectable`. |
| Selected ID absent from the reference suite | Counted in `selected_not_in_reference`; never a hit and never part of S. |
| Label outside U (for example the test was skipped) | Flagged in `labels_outside_universe`; left out of the recall denominator. Investigate, it is a data problem. |
| No labels, or label list missing | Recall and detection are N/A. Selection metrics are still computed. |
| Empty selection | Reduction 1.0 flagged; recall 0 when labels exist; speedups N/A. |
| Unstable test | Not usable as a label. It stays in U and is counted in M13. |
| Shadow arm (A, C) | Computed offline; carries `mode = shadow`; excluded from the fallback rate. |
| Missing time component | End-to-end speedup is N/A and names the missing components. |

## 4. Aggregation
- **Recall**: micro (sum of hits / sum of labels over revisions that have labels) as the headline; macro (mean of per-revision recall) alongside. Both list the pair counts.
- **Change-level recall**: with a Wilson 95% interval.
- **Reduction, speedups, overhead**: median, quartiles, minimum and maximum, with the sample size. A percentile-bootstrap interval of the median only when n >= 5 and `--bootstrap` is set.
- **Paired comparisons** (C vs A: static evidence without fallback; D vs B: static evidence with fallback; B vs A: fallback for coverage only; D vs C: fallback for the hybrid): differences on the same revisions only, with the number of pairs, median difference, the counts of changes detected by only one arm, and the median ratio of speedups. n < 5 carries the note "no confidence interval".

## 5. Input (`stie-eval-input/1.0.0`)
`revisions[]`: `revision_id`, `base_sha`, `head_sha`, `changed_source[]`, `excluded_ids[]` (optional), `labels[]` or `null`, `unstable_in_universe[]` or `null`,
`reference` {`complete`, `tests` {id: passed|failed|skipped|error|missing}, `full_suite_s`, `full_suite_with_coverage_s`},
`arms` {name: {`inventory[]` (optional), `complete`, `mode` (shadow|enforced), `selected[]`, `analysis_s`, `execution_s`, `execution_source`, `setup_s`, `coverage_collection_s`, `coverage_export_s`, `amortization_runs`, `fallback_enabled`, `fallback_triggered`, `fallback_tier`, `fallback_would_trigger`, `no_footprint[]`, `unknown_evidence[]`}}.
A synthetic example is in `metrics/examples/`; `stage_d_to_eval_input.py` builds a **pilot** input from the Stage D files.

## 6. Outputs
`integrated_metrics.csv` (revision x arm), `arm_summary.csv`, `paired_comparisons.csv`, `misses_prefill.csv`, `metrics_run.json` (command, input SHA-256, seed).
