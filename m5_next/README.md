
# M5 next-phase pack

contracts/   two schemas (M2's 1.0.0 formalized; richer 2.0.0 draft), adapter, fixtures, 56 contract tests, validator, schema diff tool
tools/       bugsinpy_correct.py, stage_d_reconcile.py, unstable_tests.py, missing_footprint_finalize.py, compare_inventories.py, stage_d_id_diagnostic.py, make_evidence.py (builds the evidence folder)
docs/        missing_footprint_final.md, production_scope_recommendation.md, messages_to_team.md, progress_update.md

Every tool prints its own command, version and input hashes into its output. Raw files are only read, never modified.
Requirements: Python 3.9+; `pip install jsonschema pytest` for contracts/.
metrics/     metric dictionary, stie_metrics.py (+21 tests), experiment protocol, miss taxonomy and review template, Stage D pilot adapter, synthetic example
research/    member-5-evaluation.md skeleton
