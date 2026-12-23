# M5 progress update (status per the leader's list)

Statuses: Completed / In progress / Blocked / Not started. "Artifact" = file produced so far.

| # | Item | Status | Artifact | Depends on |
|---|---|---|---|---|
| 1 | Shared attempt schema + M2 validation | **In progress**: M2's repo reviewed; his implicit 1.0.0 formalized (`attempt.v1.schema.json`, 7164/7164 records valid); my richer draft is now 2.0.0; adapter v1->2.0.0 validated; open points for M2 and leader | `contracts/` (2 schemas, fixtures, 56 tests, adapter), `validate_records.py`, `compare_schemas.py` | **M2** to confirm the 6 questions; **leader** to approve the v1/v2 split |
| 2 | BugsInPy correction | **In progress** (corrector written and tested on synthetic logs; not yet run on the real logs) | `tools/bugsinpy_correct.py` | none (run on `artifacts\bugsinpy_pilot`) |
| 3 | Canonical unstable-test list from M2 | **In progress**: M2's nine runs classified (793 consistently passing, 3 consistently skipped, 0 unstable); Windows-vs-canonical note still to write | `tools/unstable_tests.py` (reads M2 records) | the leader to accept the canonical environment |
| 4 | Missing-footprint + production scope | **In progress**: analysis final (`missing_footprint_final.md`); blackd cause confirmed from source; R4 unresolved; scope needs approval | `docs/production_scope_recommendation.md`, `tools/missing_footprint_finalize.py` | **Leader** (scope), **M4** |
| 5 | Stage C/D reconciliation | **In progress** (script ready, not yet run on real cases); parent-SHA coverage **Blocked** | `tools/stage_d_reconcile.py` | **M4** (parent-revision coverage, `fix_shas.csv`) |
| 6 | Integrated A-D evaluation | **Blocked** | - | **M3**, **M4**, **M2** outputs |
| 7 | Integrated metric report | **Not started** | - | item 6 |
| 8 | Joint miss review with M3 | **Not started** | - | **M3**, item 6 |
| 9 | Overhead analysis | **Not started** (local 3.17x measurement exists; it is collection overhead only, not selector overhead) | `03_04_timing/` (earlier submission) | **M2**, **M4** |
| 10 | Final M5 report and recommendation | **Not started** | - | items 1-9 |
