# Audit of M3 `m3_update` (`38ae5d6`) — HISTORICAL (Superseded by `m3_update_a5f4cd7_audit.md`)

> [!NOTE]
> Superseded on `2026-12-27` by `m3_update_a5f4cd7_audit.md` (`origin/m3_update` @ `a5f4cd7`, run `20261225-182416`), in which M3 fixed the `plan_execution` safety bug (`DISPATCH_FULL_SUITE` + `expanded_to_full_suite: true` on all unsafe/incomplete arms) and removed three zip archives. Retained as historical audit evidence.

- Audited: `2026-12-25` (read-only against `origin/m3_update` @ `38ae5d6`, evaluation run `experiments/m3/evaluation/20261224-185541/`, M4 frozen baseline `origin/m4-review-response` @ `1bbf2cc`).
- Schema version emitted: `m3-selection/2-draft`.

## Status of the 5 Items Raised on `63e828c`
| # | Item | Status in `38ae5d6` | Details |
|---|---|---|---|
| 1 | Per-test boolean `fallback_flag` inside `decisions[]` | **FIXED (20/20)** | Every decision object now has `"fallback_flag": true/false` (`issues={}` across all 20 files). |
| 2 | `selection_strategy` on Arms A & B | **FIXED (20/20)** | Arms A & B now emit `"COVERAGE_ONLY"`; Arms C & D emit `"HYBRID"`. |
| 3 | `execution` vs `execution_safe: false` | **IMPROVED (policy note remains)** | Unsafe arms (A, C, D) now emit `reason_codes: ["UNVALIDATED_SELECTION"]` instead of `"VALIDATED_SELECTION"` (Arm B stays `"VALIDATED_SELECTION"`). However `execution.action` is still `"DISPATCH_SELECTION"` with `incomplete_policy: "full-suite"` and `expanded_to_full_suite: false` even though Arms C & D are `partial` (`execution_safe: false`). M5 keeps Arms C & D quarantined (`complete=False` -> `not_computed_arm_incomplete`) in official `stie_metrics.py` output. |
| 4 | CRLF line endings on copied inventories | **NOT FIXED** | `experiments/m4/revision-data/inventories/*.txt` still have CRLF (`781–795` CRLFs per file; raw SHA differs from M4's LF copies, though canonical sorted SHA matches). |
| 5 | Branch deletions & junk files (merge blocker) | **NOT FIXED** | `m2-execution/`, `LICENSE`, `decisions/technology-log.md`, and `research/member-*.md` are still deleted on `m3_update`, and `m3_23.zip`, `m3_24_12.zip`, `m3_25.rar`, `m3_updated_20261224.zip`, `e-commerce/`, and `__pycache__/*.pyc` are still committed. Must be fixed before any merge to `main`. |

## Unblocked M5 Action Completed From `38ae5d6`
Because all 20/20 `(fix × arm)` files now pass M5's per-test field-level checks (`issues={}`, `0` duplicates, `0` out-of-inventory IDs, exact snapshot & inventory SHA match), M5 built the official five-revision pre-oracle evaluation input and ran `stie_metrics.py v1.1.0 --strict-duplicates`:
- `m5_next/tools/build_5rev_eval_input.py`
- `m5_next/evidence_v2/integrated_5rev_pre_oracle/` (`integrated_metrics.csv`, `arm_summary.csv`, `paired_comparisons.csv`, `m3_38ae5d6_partial_arms_descriptive.csv`, `metrics_run.json`)
- All recall metrics remain `N/A (labels missing)` until Hassan approves L-8 and M2 executes Step 6.
