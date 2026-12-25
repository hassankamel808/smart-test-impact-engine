# Audit of M3 `m3_update` (`63e828c`) — Follow-up to Step 3 / Step 9

- Audited: `2026-12-24` (read-only against `origin/m3_update` @ `63e828c`, evaluation run `experiments/m3/evaluation/20261224-185541/`, M4 baseline `origin/m4-review-response` @ `1bbf2cc`).
- Schema version emitted: `m3-selection/2-draft` (`contracts/m3-selection.schema.json`).

## What Passed
- **20/20** `(fix × arm)` outputs match M4's parent `snapshot_id`, `base_commit`, `head_commit`, and canonical `head_inventory.sha256` with `0` duplicates and `0` out-of-inventory IDs.
- **Arms A & B** match M4's `dynamic-selection/` identically (`253`, `542`, `38`, `110`, `284`).
- Added `changed_symbols.json`, `run_manifest.json`, `id_reconciliation.json`, `tests/test_review_fixes.py`, and renamed `CHANGED_TEST` -> `CHANGED_TEST_FILE`.

## Five Remaining Defects / Gaps Blocking Step 9 & Merge
1. **Critical branch deletions & junk files:** Commit `63e828c` deleted `m2-execution/`, `LICENSE`, `decisions/technology-log.md`, and `research/member-*.md`, and added `m3_23.zip`, `m3_24_12.zip`, `m3_updated_20261224.zip`, `e-commerce/`, and `__pycache__/*.pyc`. Must be restored/cleaned before any merge.
2. **Contradiction in `execution` vs `execution_safe`:** On Arms C & D (`analysis_completeness: "partial"`, `execution_safe: false`) and shadow Arm A (`execution_safe: false`), `execution.action` still outputs `"DISPATCH_SELECTION"` (`reason_codes: ["VALIDATED_SELECTION"]`, `expanded_to_full_suite: false`) and writes `selected_ids.txt`. Arm C remains **quarantined** in M5 evaluation until resolved.
3. **Missing per-test boolean `fallback_flag`:** Still omitted inside `decisions[]` across all 20/20 files (top-level only).
4. **`selection_strategy` on Arms A & B:** Still `"HYBRID"` on coverage-only arms.
5. **CRLF line endings on copied inventories:** `experiments/m4/revision-data/inventories/*.txt` still have CRLF endings (raw SHA differs from M4's LF copies).

## Selection Counts Observed (`20261224-185541`)
| Fix | Inv | Arm A | Arm B | Arm C (`partial`, quarantined) | Arm D (`partial`, `PATH_BASED` fallback) |
|---|---:|---:|---:|---:|---:|
| `fix-5687` | 796 | 253 | 253 | 675 | 677 (`RUN=675, FBK=2`) |
| `fix-5619` | 786 | 542 | 542 | 607 | 665 (`RUN=607, FBK=58`) |
| `fix-5666` | 784 | 38 | 38 | 569 | 665 (`RUN=569, FBK=96`) |
| `fix-5683` | 783 | 110 | 110 | 224 | 670 (`RUN=224, FBK=446`) |
| `fix-5686` | 782 | 284 | 284 | 568 | 661 (`RUN=568, FBK=93`) |
