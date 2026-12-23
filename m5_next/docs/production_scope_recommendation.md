# Production-source scope: status and recommendation (updated after M4's canonical snapshot)

## Status
- **Scope in use:** all first-party code under `src/` (`black`, `blackd`, `blib2to3`) plus `action/main.py`. M4's `experiments/m4/production-source-scope.md` states that the project lead confirmed this as the Gate 2 scope, and M4's canonical snapshot uses it (`approved_scope_after_filter`: `src`, `action/main.py`).
- M5 supports this scope. M5 asks the leader to confirm it **directly** (decision L-2), because M5 only has it second-hand.
- This **supersedes** M5's earlier proposal to keep `action/main.py` outside coverage mapping and to always-run its tests.

## Evidence
| Evidence | Finding |
|---|---|
| `pyproject.toml` | wheel `only-include = ["src"]`; `blackd` is a console script (extra `d`); Black's own coverage report omits `src/blib2to3/*` |
| M5 widened Windows run (`--cov=src`) | 755 of 796 tests mapped; `blib2to3` touched by 537 tests |
| M4 canonical snapshot (Linux, Python 3.12.16, scope `src` + `action/main.py`) | **788 of 796 mapped, 8 not** |
| `action/main.py` | the 11 `test_action.py` and 8 `test_github_action.py` tests map to it (19 of 19) |

## The 8 tests with no trustworthy footprint (M4's mandatory fallback; always selected)
`test_find_pyproject_toml_no_common_parent`, `test_find_user_pyproject_toml_windows`, `test_normalize_path_ignore_windows_junctions_outside_of_root` (Windows branch); `test_docstring_with_custom_doctest_option` (subprocess coverage missing); `test_blackd_startup_on_windows_with_many_cpus` (Windows subprocess branch); `test_feature_lists_are_up_to_date` (documentation check); two `test_no_ipynb.py` tests (optional configuration path).

## M5's earlier Windows analysis, reconciled with the canonical snapshot
| Windows class (earlier) | Tests | Canonical (M4) |
|---|---|---|
| R1 blackd | 37 | mapped, but footprint only in `src/blackd` (see risk below) |
| R1 tokenize | 2 | mapped (`src/blib2to3/pgen2/tokenize.py`) |
| R2 child process | 2 | both are among M4's 8 |
| R3 action scripts | 19 | mapped to `action/main.py` |
| R4 unexplained | 4 | 2 mapped on Linux (`test_bpo_33660_workaround`, `test_find_user_pyproject_toml_linux`: a Windows-platform effect); 2 among M4's 8 (`..._windows`, docs check) |
| S0 skipped on Windows | 16 | 3 skipped canonically (all among the 8) |
**Result:** the four R4 tests are now explained, and the "62 always-run tests" proposal is withdrawn. The Windows analysis stays as supplementary evidence only; the canonical snapshot is the primary source.

## Remaining risk: blackd tests
In the canonical mapping only 6 of 44 blackd tests have any `src/black` or `src/blib2to3` file in their footprint; 38 map to `src/blackd` only. blackd formats through a process pool, so black code runs outside the test's coverage context. In M4's five revisions, **no coverage selection (file-level or function-level) selects a blackd test**, although every revision changes `src/black`. This is not a miss yet (no blackd test is a known label), but it is a candidate miss mode for the joint review.

## Decisions requested from the leader
- L-2: confirm the scope above, directly.
- L-6: blackd tests: (a) add them to the mandatory fallback, (b) add a static rule from `src/black` to blackd tests (M3), or (c) accept the risk and rely on labels. M5 recommends (a) or (b) until labels exist.
- L-9: tests added or changed by the fix: should they always run? (a selector working from a base-revision snapshot can never select a test that does not exist there)
