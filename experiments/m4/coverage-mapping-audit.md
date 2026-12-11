# Coverage mapping audit

The Windows submission reports 693 collected node IDs, 619 with `src/black` coverage and 74 outside that matrix. Its reported `mode.py` coverage-only result is 468/693, with a 32.47% apparent reduction. The requester excluded Windows reconciliation from this submission. The archive and exact ID lists are absent from this checkout. Reconcile the original files with `python3 experiments/m4/reconcile_windows_pilot.py WINDOWS_SNAPSHOT NEW_OUTPUT_DIRECTORY`. The recovered prototype and pilot selector source remain on `origin/recover-windows-m4` at `40ef7eb`.

The Docker evidence uses the separate 796-node full M2 inventory. The M2 list and both retained coverage collection lists agree as sets. The audit script reconciles the per-test file flags in each matrix against its own line-level export.

| Docker evidence | Collected | Mapped | Missing |
| --- | ---: | ---: | ---: |
| coverage-004, `src/black` | 796 | 730 | 66 |
| coverage-005, expanded pilot | 796 | 786 | 10 |
| Canonical snapshot, approved source scope | 796 | 788 | 8 |

The expanded pilot recovers 56 footprints. Its measured coverage includes daemon and action files and excludes `src/blib2to3`. The ten remaining gaps include subprocess execution, Windows-only branches, documentation and optional-configuration checks, and two tokenizer cases outside the measured scope. The expanded pilot had a coverage finalization warning and lacks phase results. See the [Docker experiment report](DOCKER-EXPERIMENT-REPORT.md).

The [canonical snapshot](canonical-coverage-snapshot/manifest.json) measured 32 files and exported 839,981 per-test line records under the approved scope. Its two tokenizer cases now have recorded `src/blib2to3/pgen2/tokenize.py` coverage. The eight remaining gaps have individual fallback reasons. All 796 node IDs and pass/skip outcomes match the three M2 reference repeats. The canonical mapping audit also checks every file flag in the matrix against the line export. [Canonical mapping status](canonical-mapping-status.csv).

For `mode.py` in the canonical snapshot, 533 of 796 tests had direct file coverage, a reduction of 33.04%. Eight mandatory fallback IDs were disjoint from the direct hits. The exact union is 541 of 796, a reduction of 32.04%. This is a single-revision file scenario. Reproduce it with `python experiments/m4/audit_canonical_snapshot.py` after installing the validator dependency. [Canonical selected IDs](canonical-mode-selected-tests.csv).

The archived diagnostic selected IDs, per-test fallback reasons, and mapping status are in [baseline-selected-tests.csv](baseline-selected-tests.csv) and [shared-data-inventory.csv](shared-data-inventory.csv). For `mode.py`, the coverage-004 hits total 534/796. The actual ID union with mandatory diagnostic fallback totals 600/796, giving reductions of 32.91% and 24.62%, respectively. Both runs retain skipped node IDs in the denominator. Reproduce the export with `python3 experiments/m4/audit_docker_exports.py` from the repository root.

For the path baseline, the rule for the planned comparison is fixed as `tests/test_<changed-file-stem>.py` on the same target inventory, with a full-suite fallback if any changed file lacks a collected matching module or if the change list is empty. The recovered Windows hand-authored path map remains a distinct pilot. The file-based scenarios in [baseline-comparison.csv](baseline-comparison.csv) have no head SHAs or fault labels because they are diagnostics at one pinned revision.
