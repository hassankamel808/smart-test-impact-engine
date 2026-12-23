# M5 progress table (checkpoint)

Paths are inside the submission folder `m5_submission_v1/`. "Blocked by" names the person or decision.

| # | Item | Status | Exact artifact (location) | Validation or experiment performed | Blocked by |
|---|---|---|---|---|---|
| 1 | Attempt contract (v1.0.0 formalization, v2.0.0 richer schema, adapter) | In progress | `A_contract/contracts/attempt.v1.schema.json`, `attempt.v2.schema.json`, `adapters/m2_v1_to_v2.py`, fixtures | 56 contract tests; results in `A_contract/results/contract_tests_results.txt` and `contract_tests_junit.xml` | M2 (6 points), leader (L-1) |
| 2 | M2 record validation | Completed | `A_contract/results/m2_schema_validation.md`, `m2_validation_rows.csv`, `m2_adapted_validation.md`, `m2_vs_draft2_contrast.md`, `samples/` | 7164/7164 records valid against v1.0.0; adapted records valid against v2.0.0; contrast against the draft shows 0/796 | - |
| 3 | Canonical stability (nine runs) | Completed | `B_canonical_stability/` (per-test table, unstable list, skip classification, unrestricted vs restricted, Windows vs canonical, inventory diff) | 793 passing, 3 skipped, 0 unstable in nine runs; classified separately for runs 1-6 and 7-9 | Leader (L-4) to accept the environment |
| 4 | BugsInPy pilot | Completed | `C_bugsinpy/` (corrected CSV/MD, trigger-level status, raw attempt records, logs, workaround document) | Per-trigger re-classification from raw logs; bug 6 first trigger = fixture error | - |
| 5 | Missing-footprint analysis | Done against the canonical snapshot (8 tests without a trustworthy footprint; the 4 R4 tests explained); blackd risk open | `D_missing_footprint/` (final CSV, 62-test list, 16-skipped list, evidence excerpts, reports) | Widened coverage run; source evidence for blackd | Leader L-6 (blackd) |
| 6 | Production-scope recommendation | In progress | `D_missing_footprint/production_scope_recommendation.md` | Evidence from `pyproject.toml` and the widened run | Leader (L-2) |
| 7 | Stage D reconciliation (M5 Windows pilot) | In progress | `E_stage_d/` (reconciliation CSV, selector detail, absent IDs, reference test lists, diagnostics) | Reconciled against each case's own buggy/fixed XML | M4 parent snapshots and testmon NOT produced (documented); revision sets overlap in one fix; leader L-5, L-7 |
| 8 | Metric dictionary, calculator and experiment protocol | In progress (draft complete) | `F_metrics_protocol/metrics/` (dictionary, `stie_metrics.py`, protocol, example) | 21 metric tests; Stage D pilot metrics in `F_metrics_protocol/pilot_stage_d_metrics/` | Leader: thresholds and preregistration |
| 9 | Joint miss review | In progress (taxonomy and template ready) | `F_metrics_protocol/metrics/miss_taxonomy.md`, `miss_review_template.csv` | Template fields match the leader's list; review itself not started | M3 (M3-4), arm outputs |
| 10 | Integrated A-D metrics | Blocked | - | - | M3 and M4 selected IDs |
| 11 | Shared revision/test inventory | In progress | `G_m4_crosscheck/` (M4's revisions and inventory checked) | M4's IDs are inside the inventory and the counts match his summary | M4 per-revision inventories (M4-5); leader L-7 |
| 12 | Overhead analysis; final report | Skeleton only | `research/member-5-evaluation.md` | Local coverage-collection ratio 3.17x exists (not canonical) | M2, M4, items 8 to 11 |
