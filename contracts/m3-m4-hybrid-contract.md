# M3/M4 Hybrid contract

**Status: proposed by M4. Needs M3's approval.** Nothing here changes an existing field name.

## Ownership

| Concern | Owner |
| --- | --- |
| Changed files and changed symbols (qualified names) for a base/head pair | **M3**, the authoritative source |
| Static dependency analysis and static selection | M3 |
| Coverage snapshots, dynamic (coverage) selection, its fallback and provenance | M4 |
| Hybrid union, strategy choice and final output | M3 |
| Execution of the final selection in the pinned image | M1 / M2 |

M4's `dynamic_selection.py` extracts changed functions itself for now. That logic is interim. Once M3 exports changed symbols as below, M4 will take them as input instead, and record any disagreement in its provenance file.

## Revision identity

- Both sides process the same pair, given as **full 40-character SHAs**, never `HEAD` or a branch name.
- M3's static output and M4's output carry identical `base_commit` and `head_commit`. `hybrid_selector.py` already selects the full suite on a mismatch.

## M3 → M4 (proposed)

`changed_symbols.json` per pair:

```json
{"base_commit": "<sha>", "head_commit": "<sha>",
 "changes": [{"status": "M|A|D|R", "old_path": "src/black/x.py", "new_path": "src/black/x.py",
              "symbols": [{"qualname": "Class.method", "side": "base|head", "lines": [12, 13]}]}]}
```

`qualname` uses dotted nesting (`Outer.inner`, `Class.method`). Lines are 1-based. Decorator and `def` lines belong to the enclosing scope.

## M4 → Hybrid (agreed format, unchanged)

The `dynamic-selection/<fix>.json` fields are `base_commit`, `head_commit`, `changed_files_count`, `changed_files`, `total_tests`, `selected_tests_count`, `selected_tests` (`test_id`, `test_name`, `test_file`, `selection_method`, `reason`), `selection_status`, `fallback` and `fallback_reason`. Schema: `experiments/m4/dynamic-selection/dynamic-selection.schema.json`.

- `test_id` is the real pytest node ID, which the execution layer passes to pytest as is. `test_file` is repository-relative with `/` separators. M3 may normalise IDs internally for comparison, but the final Hybrid output keeps the pytest node ID and the relative path.
- **New `reason` values** for M3 to confirm: `CHANGED_TEST_FILE`, `CHANGED_TEST_DATA`, `NEW_TEST_AT_HEAD`, `FULL_SUITE_FALLBACK`. Existing values are unchanged.
- **Provenance:** `dynamic-selection/<fix>.provenance.json` (snapshot ID, commit, image digest, scope, inventory hashes, structured fallback and partial reasons). `export_for_hybrid.py` copies it to `src/output/m4_provenance.json`. The Hybrid output should keep `selection_status`, `fallback` and `fallback_reason` from M4, plus a reference to that provenance file.

## Partial results

M4 reports `selection_status: partial` whenever its coverage isn't from the base revision or the head inventory is unknown. **Proposed rule for M3:** if M3's static result is unavailable and M4's result is `partial`, select the full suite rather than `DYNAMIC_ONLY`. (`select_strategy` in `src/hybrid_selector.py` currently returns `DYNAMIC_ONLY` without checking the status. The change is M3's and the leader's to make.)

## Integration demonstration

**Run on 2026-12-19** against M3's unmodified `origin/member_3` at `129012a`, for fix-5666. The result was 13 PASS, 1 FAIL and 5 FINDING. See [experiments/m4/integration-demo/README.md](../experiments/m4/integration-demo/README.md). The open items for M3 are listed there: pytest node IDs and relative paths in the output, static analysis on the exact checkouts, carrying M4's fallback and provenance, and the Arm C rule for a partial M4 input.

The original plan:

1. M4: `python experiments/m4/export_for_hybrid.py fix-5666 <M3 checkout>` prints the base and head SHAs.
2. M3: run static analysis for exactly those SHAs, then `src/hybrid_selector.py`.
3. Check:
   - both inputs are accepted and commit compatibility passes
   - the Hybrid set equals the union of normalised, deduplicated IDs
   - M4's `partial` status and fallback text are kept
   - the final IDs run with `pytest` in the pinned image
   - with M3's static output removed, a `partial` M4 result does not produce `DYNAMIC_ONLY`

Approved by M3: ____  Date: ____
