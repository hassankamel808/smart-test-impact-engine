# M5 next-phase pack

- `contracts/` — two schemas (M2's `1.0.0` formalized; richer `2.0.0` draft), adapter `m2_v1_to_v2.py`, fixtures, 56 contract tests, validator, schema diff tool.
- `tools/` — `bugsinpy_correct.py`, `stage_d_reconcile.py` (`v1.1.0`), `unstable_tests.py`, `missing_footprint_finalize.py`, `compare_inventories.py`, `stage_d_id_diagnostic.py`, `check_m4_handoff.py`, `export_labels.py`, `make_evidence.py`.
- `metrics/` — D4 metric dictionary (`v1.1.0`), `stie_metrics.py` (`v1.1.0`, **31 passing tests** including duration-weighted reduction, separate relative time saved, storage/DB/rerun/worker overhead, paired E2E comparisons, duplicate-ID detection, and distinct JUnit `<error>` vs `<failure>`), experiment protocol, miss taxonomy and review template, Stage D pilot adapter (`v1.1.0`), synthetic example.
- `docs/` — coordination log, progress tables, missing-footprint analysis, production-scope recommendation, BugsInPy workaround note, updated team messages.
- `evidence_v2/` — integration baseline manifest (29 hashed artifacts), Steps 1–17 status matrix, producer/consumer compatibility matrix, M3 × M4 5×4 audit report & CSV/JSON, common-test oracle replay spec & SHA-256 overlay manifest, five-revision M4+M3 reconciliation, branch-local canonical stability outputs, BugsInPy raw-log correction outputs, and `v1.1.0` Stage D pilot + `292/354` diagnostic outputs.
- `research/` — `member-5-evaluation.md` (draft report skeleton, updated to latest team branches).

Every tool records its own command, version, and input hashes. Raw M2/M3/M4 files are read-only and never modified.
Canonical execution environment: M2's pinned Docker image (`sha256:97ad1d4c...`, Linux, Python 3.12.16, pytest 9.2.0, serial, restricted runner). Local Windows/Python 3.15.2 runs are supplementary pilot evidence only.
Requirements for local verification tools: Python 3.9+; `pip install jsonschema pytest`.
