# Change report (24 Dec 2026)

## Defects reproduced before fixing
1. Arm C with a commit mismatch returned an empty selection and succeeded (H1).
2. **Arm D could report the requested head, list another head's tests and mark
   them `execution_safe: true`** when static output was missing. Not in the review.
3. `Path(x).resolve()` or `A().run()` was read as a bare call, creating false
   edges and inflating "unresolved" counts (H4).
4. `eval`, `exec`, `__import__`, `import_module` and `import *` were silently
   ignored (H4, M9).
5. Git quoted non-ASCII paths, so such a changed file was not read (Phase 1).

## Modified files

| File | Change | Item | Why |
|---|---|---|---|
| src/hybrid_selector.py | Execution handoff (dispatch / full suite / refuse), exit 3, revision checks, inventory match, ID reconciliation, stale-output removal | H1, H2, H5 | Nothing partial, empty or for another head may reach M2 |
| src/run_experiment.py | Analysis and selection timeouts, fallback on static failure, stale static file removed | M8 | No hangs, no reuse of old evidence |
| src/main.py | Writes changed_symbols.json and run_manifest.json | H3, H5 | Shared export; per-phase SHAs |
| src/phase_one/change_detector.py | Unquoted UTF-8 paths | Phase 1 | Defect 5 |
| src/phase_two/symbol_analyzer.py | Non-UTF-8 source is an error | M9 | It was silently replaced |
| src/phase_three/dependency_analyzer.py | Receiver fix, constructed instances, re-export chains, module registries, fixtures by name, unsupported constructs, non-Python changes, counts by reason | H4, M9 | Defects 3, 4; blind spots |
| src/phase_four/static_test_selector.py | `CHANGED_TEST` renamed `CHANGED_TEST_FILE`; inventory hash | M4 handoff, H5 | Reason name asked for in the review |
| src/evaluate_selection.py | Measures dispatched list separately; skips refused runs | M7 | M2 may run more than the candidate list |
| experiments/run_all_experiments.py | `--repo` | H5 | Clean checkout |
| experiments/README.md, ENGINEERING_REPORT.md | Execution rule; outdated statements marked | Docs | Accuracy |

## New files
- `src/changed_symbols.py`, `src/run_manifest.py` (H3, H5)
- `contracts/` schemas, fixtures, README (H3, Step 1, Step 8). All drafts
- `scripts/replay.py`, `replay_hybrid.py`, `summarize_unresolved.py` (H2, H4, H5)
- `scripts/execute_in_image.py`, `record_ids_plugin.py` (H6)
- `scripts/run_tests_without_pytest.py` (stand-in runner)
- `tests/test_review_fixes.py`, `tests/schema_check.py` (M9, M10)
- `.github/workflows/tests.yml`, `requirements-dev.txt`, `.gitignore` (CI, L11)
- `experiments/m3/replay-hybrid-only/`, `experiments/m3/evaluation/README.md`
- `reports/verification/`, `reports/literature_matrix.md`, `reports/M3_presentation_draft.pptx`

## Removed
All `__pycache__/*.pyc` files (L11).

## Behaviour changes to tell the team
- `selected_ids.txt` now means "safe to execute". The research list is
  `candidate_ids.txt`, and `selected_tests` in the JSON is unchanged in meaning.
- A refused run exits 3. `run_all_experiments.py` counts it as failed.
- Schema version is `m3-selection/2-draft`.
- Arms A-D are otherwise kept as they were.
