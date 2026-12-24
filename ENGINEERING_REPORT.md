# M3 Static Analysis and Hybrid Integration: Engineering Report

> **Update 24 Dec 2026.** The sections below describe run `20261223-005854` and
> are kept as history. See CHANGE_REPORT.md and VERIFICATION_REPORT.md for the
> current state. No longer accurate below: the arm C/D execution behaviour, "no
> analysis-timeout fallback", "evaluate_selection.py is unchanged", the file
> list, and "the research report is useful" (the DOCX holds only a title).


Run ID: `20261223-005854`. Python 3.12.3, pytest 9.2.0, git 2.43.0, Black cloned from github.com/psf/black.
Not used: Docker, or M2's restricted runner.

## Summary

- All 20 runs (5 fixes x arms A-D) complete. 24 regression tests pass. All 20 results validate against the draft schema.
- Selected IDs from all five arm C results were run with local pytest: requested and executed IDs are identical, all pass.
- Head collections match M4's inventory count and SHA256 for all five fixes.
- Fault check (head tests against base `src/`): 13 tests fail because of the old code. Every arm selects all 13.
- **Coverage alone (arm A) already catches all 13. These five fixes show no recall gain from static analysis.**
- **Static selection is broad** (27% to 85% of the suite), because most tests go through `black.format_str`.

## A. Issues found

1. Phase 3 parsed whatever was checked out, not the head commit.
2. Phase 4 always used one inventory (796 tests, the fix-5687 head) for every fix.
3. No edges for inheritance, overrides, `getattr(self, f"visit_{..}")`, local instances, callbacks, class use or fixtures. This is why fix-5666, 5686 and 5687 selected 0 static tests.
4. Relative imports in `__init__.py` resolved one level too high; stdlib names could match internal submodules; bare names could resolve to class methods.
5. Unresolved calls were not classified. Test data was indexed as source.
6. Importers of a renamed or deleted module were treated as external.
7. Property getter/setter pairs overwrote each other. Module-level changes were invisible. Git type changes were dropped.
8. Changed and new tests had no explicit selection rule in M3.
9. Path fallback accepted a partial map and collected from the current checkout.
10. Inventory hashes were not verified. Backslashes inside parameter IDs were rewritten.
11. A missing static result or stale snapshot stopped arm D instead of running the full suite.
12. Arms A and B did not exist; results could be overwritten; paths were absolute.
13. `run_all_experiments.py` had a 41-character head SHA for fix-5686.

### Inventory hash
M4's SHA256 is over the **sorted** IDs joined with LF plus a final newline, not over the file bytes (the files use CRLF).
For fix-5619 this gives the expected `e67d7d53...e4a719` with 786 tests.

## B. Files modified

| File | Change and reason |
|---|---|
| phase_one/change_detector.py | Keep type changes (issue 7) |
| phase_two/symbol_extractor.py, symbol_comparator.py, symbol_analyzer.py | Merge same-name definitions, qualified names on added/deleted, module-level change flag |
| phase_three/dependency_analyzer.py | Issues 3-6; categories, skip reasons, duration, direct callers, relative paths |
| phase_four/static_test_selector.py | Changed/new test rules, zero-selection explanation, ID validation |
| main.py | Analyze an export of the head commit; accept inventories (issues 1, 2) |
| hybrid_selector.py | Arms A-D, hash check, safe fallback, one decision per test, counts, selected_ids.txt. Removed pytest collection and the hardcoded `black` path |
| run_experiment.py, experiments/run_all_experiments.py | Pass inventories, A-D, no overwrite, relative paths, SHA fix |
| experiments/README.md | A-D and fallback rules |
| New: tests/, contracts/m3-selection.schema.json | Regression tests, **draft** contract |

When M4 files are missing or corrupt, arms B and D run the full suite. It is marked `execution_safe: false` if no provenance hash can verify the inventory.

M4 files are unchanged.

## C. Already fixed before this work
Rename fields (`old_path`/`new_path`/`old_file`), qualified names on modified symbols, full SHA resolution,
path-style pytest IDs, static status in completeness, base/head and provenance checks, rejection of unknown static IDs.

## D. Results

Commands:

    git clone https://github.com/psf/black.git black
    python experiments/run_all_experiments.py
    python -m pytest tests -q

### Before and after (fix-5619)
"Before" is the received code run here with Black checked out at the 5619 head. Your saved reports show other numbers
(1944 functions, 1334 edges, 3468 unresolved), probably from a different checkout.

| Metric | Before | After |
|---|---|---|
| Functions indexed | 1824 | 1105 (test data excluded) |
| Dependency edges | 1257 | 2252 |
| Unresolved calls | 3197 | 709 (external now counted separately) |
| Ignored built-in / external | 1557 / 762 | 1460 / 2581 |
| Status | partial | partial |

Deleted symbols in these five fixes: 0. Deleted-caller detection is covered by a unit test.

### Selected tests

| Fix | Inventory | Static before | Static after | D before | A / B / C / D after | D tier |
|---|---|---|---|---|---|---|
| 5619 | 786 | 479 | 571 | 658 | 542 / 542 / 603 / 665 | path |
| 5666 | 784 | 0 | 555 | 564 | 38 / 38 / 560 / 665 | path |
| 5683 | 783 | 104 | 210 | 664 | 110 / 110 / 215 / 670 | path |
| 5686 | 782 | 0 | 553 | 569 | 284 / 284 / 560 / 661 | path |
| 5687 | 796 | 0 | 673 | 575 | 253 / 253 / 675 / 677 | path |

Analysis time: A/B under 0.1 s, C/D about 3-4 s on this machine (excludes coverage collection and test execution).

### Why fix-5686 and 5687 were zero
- 5686: `lines.can_omit_invisible_parens` leads up to `linegen.right_hand_split_with_omits`, which `transform_line` passes as a callback value. The old graph had no edge for that.
- 5687: `strings.fix_multiline_docstring` is called from `visit_STRING`, reached only through `getattr(self, f"visit_{name}")`.

### Inventory SHA256 (head)
- fix-5619: 786 tests, `e67d7d531d798fd309dc054dfd7149fe9071ceb4bdbd4e235934600186e4a719`
- fix-5666: 784 tests, `a05919f319a83844bece90e280bfd3f5b37734508ebfaadbffca4e4cf8c9319c`
- fix-5683: 783 tests, `9030426f04d1c6cf47223e15cc9f05e8c5ff2ddc4f0719f035f210a550f19dd9`
- fix-5686: 782 tests, `77a6ee87ed2f94b6faf36750525c165f5d3a8c3620feb4f68617c49505654d26`
- fix-5687: 796 tests, `b49278c9508cc5458f93fce87520d10c442f22969a4176e54ae32c9102288562`

## E. Remaining issues
- Graph is still partial: about 590 internal unresolved, 81 dynamic and 37 import/alias calls. Module-level dictionaries and decorators-as-registries are not tracked.
- Path-map fallback is a heuristic. The map carries no revision identity, so these results have `execution_safe: false`.
- The contract is a draft. M4, M5 and M1 have not agreed it.
- M2's Docker runner was not exercised. The pytest run here was local.
- The fault check is mine, not M5's approved labels.
- evaluate_selection.py is unchanged (hardcoded Windows path, lowercased IDs).
- No analysis-timeout fallback.
- The local verification scripts (ID reconciliation, fault check) are not included in the project.
- Research report, literature matrix and presentation are not written.
- Tracked .pyc files: the upload had no .git, so run `git rm -r --cached "*__pycache__*"` in your repo.
- Older folders under experiments/m3/evaluation/ are kept as history and are superseded.

## F. Assessment

| Area | Status |
|---|---|
| Phase 1 | COMPLETE for the tested cases |
| Phase 2 | COMPLETE for the tested cases |
| Phase 3 | PARTIAL |
| Phase 4 | PARTIAL (depends on Phase 3; broad selection) |
| Hybrid integration | PARTIAL (draft contract, no M2 Docker run) |

## Answers to the review questions

| # | Question | Status | Answer |
|---|---|---|---|
| 1 | One ID format | Completed | Inventory node IDs everywhere; hash-verified |
| 2 | Zero static selection | Completed | Missing edges; see section D |
| 3 | Static completeness | Completed | Was already checked; now tested |
| 4 | Partial path map | Completed | Full suite |
| 5 | Head revision for collection | Completed | Fallback uses the verified head inventory; analysis uses a head export |
| 6 | Repository path | Completed | Hybrid no longer needs it |
| 7 | New/modified tests | Completed | Selected by NEW_TEST_AT_HEAD / CHANGED_TEST rules |
| 8 | Snapshot and inventory identity | Partial | SHA, snapshot revision, count, SHA256, digest format checked. Snapshot manifest and image not verified |
| 9 | Why partial | Completed | Static graph is partial. M4 inputs in this upload say complete |
| 10 | A and B | Completed | Same implementation |
| 11 | M2 execution | Partial | Local pytest matches; M2 runner still needed (M2) |
| 12 | Python 3.14 bytecode | Partial | The names show CPython 3.14 was used locally; old outputs record no environment. New runs use 3.12.3 |
| 13 | Contract with M4 | Blocked (M4) | Draft ready |
| 14 | M5 handoff | Blocked (M5) | Decisions per test ready for review |
| 15 | Research deliverables | Not implemented | You need to set a date |
