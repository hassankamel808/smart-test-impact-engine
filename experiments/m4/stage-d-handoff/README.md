# M4 handoff for Stage D / M5

Regenerated on 2026-12-19 by `revision-pipeline/run_revisions.sh` (which runs `python experiments/m4/build_stage_d_handoff.py BLACK_CLONE --revision-data revision-data`). Every selector here uses **the fix's own parent snapshot and the head revision's own inventory**.

| Request | File | Status |
| --- | --- | --- |
| Fix SHA to parent SHA | [fix_shas.csv](fix_shas.csv) | **Final.** Five single-parent upstream fixes, with changed files split into production, test and other. |
| Parent-revision coverage snapshots | [../revision-data/snapshots/](../revision-data/snapshots/) | **Completed.** One per parent. They are structurally valid and technically validated by M4. Formal approval is pending ([approval record](../../../decisions/m4-snapshot-approval.md)). |
| Per-revision inventories (parent and head) | [../revision-data/inventories/](../revision-data/inventories/) | **Completed.** Collect-only, from each revision's own image. |
| Full-suite outcomes | parent: `../revision-data/snapshots/<parent>/test-results.json`; head: [../revision-data/full-suite/](../revision-data/full-suite/) | **Completed.** Every suite passes at both revisions (3 skips each). |
| Path-rule selected IDs | [selected-tests-path.csv](selected-tests-path.csv) | **Completed.** Frozen rule `tests/test_<stem>.py`, otherwise the full suite. |
| Coverage.py selected IDs (file-level) | [selected-tests-coveragepy.csv](selected-tests-coveragepy.csv) | **Completed.** `coverage-only`, and `coverage-conservative` (direct hits plus that parent's 7 mandatory fallback tests). |
| M4 dynamic (function-level) selection | [../dynamic-selection/](../dynamic-selection/) | **Completed.** `selection_status: complete` for all five, with per-test trace and provenance. |
| testmon selected IDs | [selected-tests-testmon.csv](selected-tests-testmon.csv) | **Completed.** The IDs are from run 1; two repeats selected the same IDs ([testmon-repeats/](../testmon-repeats/README.md)). pytest-testmon 2.4.2. Fresh state at the parent, then a copy of that state at the head. Raw runs are in [../revision-data/testmon/](../revision-data/testmon/). |
| Snapshot provenance | each fix's `../dynamic-selection/<fix>.provenance.json`, and the parent's `manifest.json` | **Completed.** [snapshot-provenance.json](snapshot-provenance.json) here still describes the canonical `0aa7ce69` snapshot only. |
| Counts per revision and selector | [selection-summary.csv](selection-summary.csv) | Every row is `parent revision`. |
| Fault-revealing labels, recall, miss analysis | — | **Blocked on M5.** No test fails at any revision, so labels need an oracle that M5 approves (for example, the fix's new or changed tests against the parent's source). M4 can run it in the same images. |

## Path rule as applied

The frozen rule is `tests/test_<changed-file-stem>.py`, otherwise the full suite. It applies to **in-scope production files** (`src/**.py`, `action/main.py`), against the head inventory. Changed tests and fixtures are listed separately in `fix_shas.csv`, and `CHANGES.md` and docs are out of scope. Only fix-5666 (`trans.py` → `tests/test_trans.py`, 2 tests) avoids the full suite. The rule is intentionally the simplest one, and it was not changed after the results.

## Earlier pilot

The previous version of this folder used the single `0aa7ce69` snapshot for every fix, which meant later-revision coverage for four of them. It remains in git history at `3aeed22` as the qualified pilot. Don't mix it with these results.
