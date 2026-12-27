# Audit of M3 `m3_update` (`a5f4cd7`) — Execution-Safety Fix Verification (Finding C2 / Step 9)

- Audited: `2026-12-27 UTC` (read-only against `origin/m3_update` @ `a5f4cd7245d1ea79dc1315dcffdb2c17482508eb`, evaluation run `experiments/m3/evaluation/20261225-182416/`, M4 frozen baseline `origin/m4-review-response` @ `1bbf2cc`).
- Supersedes `m3_update_38ae5d6_audit.md` (`20261224-185541`) and historical `m3_5x4_audit_report.md` (`04211f1`).
- Schema version emitted: `m3-selection/2-draft`.

## 1. Execution-Safety Fix Verified (`src/hybrid_selector.py:plan_execution`)
In commit `a5f4cd7` (`38ae5d6..a5f4cd7`), M3 updated `plan_execution` so an unsafe or incomplete selection (`safe == False`) is **never** dispatched as `DISPATCH_SELECTION`:
- If `policy == "refuse"` and `not safe` -> returns `"REFUSE", [], ["INCOMPLETE_EVIDENCE"]`.
- Otherwise, if `not safe` -> returns `"DISPATCH_FULL_SUITE", sorted(inventory), ["FULL_SUITE_FALLBACK"]`.
- Regression tests in `tests/test_review_fixes.py` (`test_arm_c_incomplete_evidence_broadens`, `test_refuse_policy_writes_no_dispatch_list`, `test_end_to_end_four_arms_and_artifacts`, etc.) verify this behavior.

## 2. Full 5×4 Verification Matrix (`experiments/m3/evaluation/20261225-182416/`)

| Fix | Arm | Strategy | Completeness | `execution_safe` | `execution.action` | `expanded_to_full_suite` | `candidate_ids.txt` | `selected_ids.txt` (dispatched) | Head Inventory | Duplicates / Unresolved |
|---|---|---|---|---|---|---|---:|---:|---:|---|
| `fix-5687` | A (shadow) | `COVERAGE_ONLY` | `complete` | `false` | `DISPATCH_FULL_SUITE` | `true` | 253 | 796 | 796 | 0 / 0 |
| `fix-5687` | B (enforced) | `COVERAGE_ONLY` | `complete` | `true` | `DISPATCH_SELECTION` | `false` | 253 | 253 | 796 | 0 / 0 |
| `fix-5687` | C (shadow) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 675 | 796 | 796 | 0 / 0 |
| `fix-5687` | D (enforced) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 677 | 796 | 796 | 0 / 0 |
| `fix-5619` | A (shadow) | `COVERAGE_ONLY` | `complete` | `false` | `DISPATCH_FULL_SUITE` | `true` | 542 | 786 | 786 | 0 / 0 |
| `fix-5619` | B (enforced) | `COVERAGE_ONLY` | `complete` | `true` | `DISPATCH_SELECTION` | `false` | 542 | 542 | 786 | 0 / 0 |
| `fix-5619` | C (shadow) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 607 | 786 | 786 | 0 / 0 |
| `fix-5619` | D (enforced) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 665 | 786 | 786 | 0 / 0 |
| `fix-5666` | A (shadow) | `COVERAGE_ONLY` | `complete` | `false` | `DISPATCH_FULL_SUITE` | `true` | 38 | 784 | 784 | 0 / 0 |
| `fix-5666` | B (enforced) | `COVERAGE_ONLY` | `complete` | `true` | `DISPATCH_SELECTION` | `false` | 38 | 38 | 784 | 0 / 0 |
| `fix-5666` | C (shadow) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 569 | 784 | 784 | 0 / 0 |
| `fix-5666` | D (enforced) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 665 | 784 | 784 | 0 / 0 |
| `fix-5683` | A (shadow) | `COVERAGE_ONLY` | `complete` | `false` | `DISPATCH_FULL_SUITE` | `true` | 110 | 783 | 783 | 0 / 0 |
| `fix-5683` | B (enforced) | `COVERAGE_ONLY` | `complete` | `true` | `DISPATCH_SELECTION` | `false` | 110 | 110 | 783 | 0 / 0 |
| `fix-5683` | C (shadow) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 224 | 783 | 783 | 0 / 0 |
| `fix-5683` | D (enforced) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 670 | 783 | 783 | 0 / 0 |
| `fix-5686` | A (shadow) | `COVERAGE_ONLY` | `complete` | `false` | `DISPATCH_FULL_SUITE` | `true` | 284 | 782 | 782 | 0 / 0 |
| `fix-5686` | B (enforced) | `COVERAGE_ONLY` | `complete` | `true` | `DISPATCH_SELECTION` | `false` | 284 | 284 | 782 | 0 / 0 |
| `fix-5686` | C (shadow) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 568 | 782 | 782 | 0 / 0 |
| `fix-5686` | D (enforced) | `HYBRID` | `partial` | `false` | `DISPATCH_FULL_SUITE` | `true` | 661 | 782 | 782 | 0 / 0 |

## 3. Automated Validation Results (Logged in `evidence_v2/test_logs/`)
- **Schema validation (`m3-selection.schema.json`):** `20/20 PASS` (`test_logs/m3_m4_m1_live_handoff_validation.log`).
- **Execution-safety invariant check (Finding C2):** `20/20 PASS` — zero unsafe/incomplete arms emit `DISPATCH_SELECTION`; every `DISPATCH_FULL_SUITE` run has `expanded_to_full_suite: true` and `len(selected_ids.txt) == head_inventory_count`.
- **Cross-interface reason-code & symbol crosswalk vs M4 (`1bbf2cc`):** `100%` exact function/method overlap across all 5 fixes (`1/1, 3/3, 1/1, 1/1, 1/1`) and `0` M4 reason codes dropped in Arm B (`m3_m4_reason_and_symbol_crosswalk.{md,json}`).

## 4. Remaining Non-Safety Items for M3
1. **Formal contract sign-off:** Explicit confirmation from M3 accepting `contracts/m3-m4-hybrid-contract.md` and confirming `experiments/m3/evaluation/20261225-182416/` (`a5f4cd7`) as the official 5-fix M3 run.
2. **Merge PR hygiene (when opening a PR to `main`):** M3 deleted `m3_23.zip`, `m3_24_12.zip`, and `m3_updated_20261224.zip` in `a5f4cd7`, and informed M5 that `m3_update` is a personal staging branch that will **not** be merged directly to `main`. When M3 opens a clean merge branch off `main`, it must preserve all shared repo files (`m2-execution/`, `research/`, `decisions/`, `LICENSE`, etc.) and exclude `m3_25.rar`, `e-commerce/`, `__pycache__/*.pyc`, and the superseded `20261224-185541/` run folder.
3. **Evaluation handling of Arms C & D:** Arms C and D remain `analysis_completeness: "partial"` (now safely expanded to `DISPATCH_FULL_SUITE` at execution time). Per P0.2, M5 continues to quarantine Arms C and D (`complete=False` -> `not_computed_arm_incomplete`) in official `stie_metrics.py` output and publishes both their safe dispatched full-suite counts and descriptive candidate counts separately in `m3_a5f4cd7_partial_arms_descriptive.csv`.
