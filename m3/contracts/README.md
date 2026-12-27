# M3–M4 contract: DRAFT, not approved

No owner (M1, M4, M5, Hassan) has approved anything in this folder. The M4
contract named in the review (`contracts/m3-m4-hybrid-contract.md`) was not in
the M3 upload, so these files have not been checked against it.

| File | Content |
|---|---|
| m3-selection.schema.json | `hybrid_results.json` |
| changed_symbols.schema.json | `changed_symbols.json` |
| fixtures/ | Valid examples of both |

## Test IDs
Exact pytest node IDs, taken from the head inventory.

## Reason values
Asked for in the review: `CHANGED_TEST_FILE`, `CHANGED_TEST_DATA`,
`NEW_TEST_AT_HEAD`, `FULL_SUITE_FALLBACK`.

Also emitted by M3 and needing agreement: `CHANGED_TEST_SUPPORT`,
`STATIC_DEPENDENCY`, `DYNAMIC_COVERAGE`, `PATH_BASED_FALLBACK`,
`NO_SELECTING_EVIDENCE`. M4's own reasons are passed through.

Execution reason codes: `VALIDATED_SELECTION`, `FULL_SUITE_FALLBACK`,
`COMMIT_MISMATCH`, `NO_VERIFIED_HEAD_INVENTORY`, `INCOMPLETE_EVIDENCE`,
`ANALYSIS_TIMEOUT`, `ANALYSIS_FAILED`.

## Execution rule
M2 runs `selected_ids.txt` only. It is absent when `execution.action` is
`REFUSE`, and the CLI then exits with code 3. `candidate_ids.txt` is research
data and must never be executed.

## Pending decisions
1. Hassan: default for unsafe selections, `full-suite` (current) or `refuse`.
2. Hassan/M4: whether arm B (coverage only, complete M4 evidence) may be
   execution safe, as it is today.
3. M4: provenance fields and the extra reason values.
4. M1: exit code 3 and the `execution` block.
