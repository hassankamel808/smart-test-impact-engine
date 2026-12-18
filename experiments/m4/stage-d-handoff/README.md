# M4 handoff for Stage D

Regenerate with `python experiments/m4/build_stage_d_handoff.py PATH_TO_BLACK_CLONE`. The script reads parents and changed files from git and selections from [canonical-mapping-status.csv](../canonical-mapping-status.csv).

| Request | File | Status |
| --- | --- | --- |
| Fix SHA to parent SHA | [fix_shas.csv](fix_shas.csv) | **Final.** Five upstream fixes, each a single-parent commit. Parents come from `git show --format=%P`, and changed files are split into production, test and other. |
| Parent-revision coverage snapshots | `../revision-data/snapshots/` | **Pipeline ready, not yet run.** See below. |
| Path-based selected IDs | [selected-tests-path.csv](selected-tests-path.csv) | **Qualified pilot.** |
| Coverage.py selected IDs | [selected-tests-coveragepy.csv](selected-tests-coveragepy.csv) | **Qualified pilot.** Includes `coverage-only` and `coverage-conservative` (direct hits plus 8 mandatory fallback tests). |
| testmon selected IDs | [selected-tests-testmon.csv](selected-tests-testmon.csv) | **Pipeline ready, not yet run.** See below. |
| Snapshot provenance | [snapshot-provenance.json](snapshot-provenance.json) | **Final** for the only snapshot that exists. |
| Revision and test inventory | [fix_shas.csv](fix_shas.csv) and [../shared-data-inventory.csv](../shared-data-inventory.csv) | Revisions are final. The test inventory covers the pinned commit only (796 nodes). |
| Counts per revision and selector | [selection-summary.csv](selection-summary.csv) | Summary of the files above. |

## Why the selections are a qualified pilot

There is one coverage snapshot, at `0aa7ce69` (fix 5687's **head**, committed 2026-11-16). Every selection uses its footprints and its 796-node inventory. Three things follow from that:

- No base in this table is the snapshot commit, so none of these are parent-revision results.
- Fixes 5619, 5666, 5683 and 5686 have parents dated 12–13 Nov, so they are selected with footprints from a *later* revision. That is future data, and `selection-summary.csv` marks it in the `snapshot_vs_parent` column.
- Parent inventories differ from the pinned one. For example, fix 5687's four new doctest fixtures don't exist at its parent, so `tests/test_format.py` parametrisations differ.

Stage D should therefore label these results as a qualified pilot.

## Path rule as applied

The frozen rule is `tests/test_<changed-file-stem>.py`, falling back to the full suite. Here it is applied to **in-scope production files** (`src/**.py`, `action/main.py`). Changed tests and fixtures are listed separately in `fix_shas.csv`, and `CHANGES.md` and docs are out of scope. Only fix 5666 (`trans.py` → `tests/test_trans.py`, 2 tests) avoids the full suite. If the rule were applied to every changed file, all five fixes would fall back to the full suite, because each one touches `CHANGES.md`.

## Parent snapshots and testmon

Both have to run in Docker, inside images built from the pinned M2 image, and the Windows workstation used for this handoff can't run Docker. The pipeline that produces them is [../revision-pipeline/](../revision-pipeline/README.md). It builds a revision image per parent and head `FROM black-ref:0aa7ce6`, so the dependencies and base digest are identical. It then collects each parent's coverage snapshot and both inventories, and runs testmon (fresh parent state, then head). Finally it regenerates this folder. When it has run, rows in `selection-summary.csv` show `parent revision`, and `selected-tests-testmon.csv` is filled. Until then, everything here is the qualified pilot described above.
