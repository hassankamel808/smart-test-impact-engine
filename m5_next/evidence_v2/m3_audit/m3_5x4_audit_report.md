# [HISTORICAL — SUPERSEDED] M3 A-D x M4 Five-Revision Field-Level Completeness Audit (`04211f1`)

> **HISTORICAL RECORD ONLY (Audit Finding L1):** This report audited M3's earlier `origin/new_member_3` (`04211f1`) outputs. Its findings on missing per-test `fallback_flag` and `"HYBRID"` on Arms A/B were **fixed** by M3 in `origin/m3_update` (`38ae5d6`). For the **current** audit and cross-interface crosswalk, see `m3_update_38ae5d6_audit.md` and `m3_m4_reason_and_symbol_crosswalk.md`.

- Generated: `2026-12-25T11:10:43+00:00`
- M3 source: `origin/new_member_3` @ `04211f16f2c545f17500fd143fd9a7f57bed898b` (`experiments/m3/evaluation/20261223-015502`)
- M4 source: `origin/m4-review-response` @ `1bbf2cca4c0b793337ba4d8cbffad92c1fc98138`
- Note: M3 outputs were **audited read-only, never recreated or modified**.

## Summary findings

- **Revision & snapshot alignment (PASS):** All 20/20 `(fix x arm)` files match M4's parent `snapshot_id`, `snapshot_commit == base_commit`, `base_commit`, `head_commit`, and canonical `head_inventory.sha256`.
- **Inventory node-ID reconciliation (PASS):** All 20/20 files have `len(decisions) == head_inventory_count`, `0` duplicate decision IDs, `0` IDs outside the matching head inventory, and `selected_ids.txt == {RUN, RUN_FALLBACK}`.
- **Arm A/B exact parity with M4 dynamic selection (PASS):** Both Arms A and B match M4's `dynamic-selection/<fix>.json` exactly across all 5 fixes (`253`, `542`, `38`, `110`, `284`).
- **Arm C safety quarantine (CRITICAL — P0.2):** All 5/5 Arm C runs report `analysis_completeness: "partial"` (`Static selection status is 'partial'.`), `fallback_flag: false`, and `execution_safe: false`. **Arm C MUST be quarantined/marked unsafe and NOT treated as a complete comparable arm.**
- **Arm D fallback disclosure (IMPORTANT):** All 5/5 Arm D runs report `analysis_completeness: "partial"`, `fallback_flag: true`, `fallback_tier: "PATH_BASED"`, and `execution_safe: false` (`RUN_FALLBACK` adds `+2`, `+62`, `+105`, `+455`, `+101` tests). Because `execution_safe` is `false` even on Arm D, M3 must confirm why before M2 execution.
- **Per-test schema gap #1:** All 20/20 files omit a per-test boolean `fallback_flag` inside `decisions[]` (only `fallback_tier` is present per test; `fallback_flag` exists only at top-level).
- **Schema gap #2:** `selection_strategy` is set to `"HYBRID"` even for Arms A and B (which are coverage-only).
- **Line-ending finding:** M3's committed copies of `experiments/m4/revision-data/inventories/*.txt` have CRLF line endings (raw file SHA-256 differs from M4's LF copies), though the canonical sorted inventory SHA inside provenance matches.
- **Execution gap (OPEN):** None of the 20 M3 selections have been executed in M2's canonical Docker/restricted runner yet; oracle fault labels are not yet executed.

## Five-revision x four-arm completeness matrix

| Fix | Arm | Inv | Decs | Sel | RUN | FBK | SKIP | Match M4 | FB Flag / Tier | Exec Safe | Completeness | Time (s) | Quarantine / Action |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|---|---:|---|
| fix-5687 | A | 796 | 796 | 253 | 253 | 0 | 543 | True | False / None | False | `complete` | 0.2052 | Shadow only |
| fix-5687 | B | 796 | 796 | 253 | 253 | 0 | 543 | True | False / None | True | `complete` | 0.1910 | OK (needs M2 exec) |
| fix-5687 | C | 796 | 796 | 675 | 675 | 0 | 121 | n/a | False / None | False | `partial` | 4.8749 | QUARANTINE (partial, no fallback) |
| fix-5687 | D | 796 | 796 | 677 | 675 | 2 | 119 | n/a | True / PATH_BASED | False | `partial` | 4.0840 | DISCLOSE (partial + PATH_BASED fallback, exec_safe=False) |
| fix-5619 | A | 786 | 786 | 542 | 542 | 0 | 244 | True | False / None | False | `complete` | 0.2080 | Shadow only |
| fix-5619 | B | 786 | 786 | 542 | 542 | 0 | 244 | True | False / None | True | `complete` | 0.1669 | OK (needs M2 exec) |
| fix-5619 | C | 786 | 786 | 603 | 603 | 0 | 183 | n/a | False / None | False | `partial` | 4.0115 | QUARANTINE (partial, no fallback) |
| fix-5619 | D | 786 | 786 | 665 | 603 | 62 | 121 | n/a | True / PATH_BASED | False | `partial` | 4.0397 | DISCLOSE (partial + PATH_BASED fallback, exec_safe=False) |
| fix-5666 | A | 784 | 784 | 38 | 38 | 0 | 746 | True | False / None | False | `complete` | 0.1467 | Shadow only |
| fix-5666 | B | 784 | 784 | 38 | 38 | 0 | 746 | True | False / None | True | `complete` | 0.1442 | OK (needs M2 exec) |
| fix-5666 | C | 784 | 784 | 560 | 560 | 0 | 224 | n/a | False / None | False | `partial` | 3.7097 | QUARANTINE (partial, no fallback) |
| fix-5666 | D | 784 | 784 | 665 | 560 | 105 | 119 | n/a | True / PATH_BASED | False | `partial` | 3.8834 | DISCLOSE (partial + PATH_BASED fallback, exec_safe=False) |
| fix-5683 | A | 783 | 783 | 110 | 110 | 0 | 673 | True | False / None | False | `complete` | 0.1707 | Shadow only |
| fix-5683 | B | 783 | 783 | 110 | 110 | 0 | 673 | True | False / None | True | `complete` | 0.1534 | OK (needs M2 exec) |
| fix-5683 | C | 783 | 783 | 215 | 215 | 0 | 568 | n/a | False / None | False | `partial` | 3.7149 | QUARANTINE (partial, no fallback) |
| fix-5683 | D | 783 | 783 | 670 | 215 | 455 | 113 | n/a | True / PATH_BASED | False | `partial` | 3.7512 | DISCLOSE (partial + PATH_BASED fallback, exec_safe=False) |
| fix-5686 | A | 782 | 782 | 284 | 284 | 0 | 498 | True | False / None | False | `complete` | 0.2018 | Shadow only |
| fix-5686 | B | 782 | 782 | 284 | 284 | 0 | 498 | True | False / None | True | `complete` | 0.1581 | OK (needs M2 exec) |
| fix-5686 | C | 782 | 782 | 560 | 560 | 0 | 222 | n/a | False / None | False | `partial` | 4.1522 | QUARANTINE (partial, no fallback) |
| fix-5686 | D | 782 | 782 | 661 | 560 | 101 | 121 | n/a | True / PATH_BASED | False | `partial` | 3.8911 | DISCLOSE (partial + PATH_BASED fallback, exec_safe=False) |

## Reason code vocabulary observed

| Reason code | Occurrences across 20 files |
|---|---:|
| `NO_SELECTING_EVIDENCE` | 7319 |
| `STATIC_DEPENDENCY` | 4894 |
| `COVERED_CHANGED_CODE` | 3680 |
| `PATH_BASED_FALLBACK` | 2810 |
| `CHANGED_TEST_FILE` | 964 |
| `CHANGED_TEST` | 658 |
| `NO_TRUSTED_FOOTPRINT` | 140 |
| `COVERED_CHANGED_FILE` | 108 |
| `NEW_TEST_AT_HEAD` | 52 |
| `CHANGED_TEST_DATA` | 30 |
