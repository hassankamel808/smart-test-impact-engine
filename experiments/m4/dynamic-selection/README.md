# Dynamic test selection (function-level coverage)

This is M4's input to the Hybrid. Regenerate with `python experiments/m4/dynamic_selection.py PATH_TO_BLACK_CLONE [--revision-data DIR]`, then check the outputs with `python experiments/m4/validate_dynamic_selection.py`.

## Output

Each fix has three files:

| File | Content |
| --- | --- |
| `<fix>.json` | The agreed Hybrid format, unchanged field set ([dynamic-selection.schema.json](dynamic-selection.schema.json)). This is the only file M3 reads. |
| `<fix>.provenance.json` | Snapshot identity, image digest and scope, plus inventory paths, counts and SHA-256 for snapshot, base, head and selection. Also every changed file with its handling, the changed functions, and structured fallback and partial reasons. Lists new tests at head, deleted tests, and the mandatory fallback set. |
| `<fix>.trace.json` | Per selected test: its reason and all evidence. For `COVERED_CHANGED_CODE` this is the file, function, snapshot span, changed base and head lines, and the covered lines inside the function. |

`test_id` is the exact pytest node ID. `test_file` is the part before the first `::`, and `test_name` is the last `::` segment. To hand one fix to M3's `src/hybrid_selector.py`, run `python experiments/m4/export_for_hybrid.py FIX_ID M3_CHECKOUT`.

### Meaning of `total_tests`

`total_tests` is the size of the **selection inventory**: the tests collected at the fix's **head** revision. It has the same meaning for all five fixes, and it is the denominator for every selection-size figure. Head is used because the selection runs there, so tests the fix adds are counted and tests it deletes are not. The parent inventory is used only with the parent's coverage and to detect added and deleted tests.

| Fix | Parent inventory | Head inventory = `total_tests` | Selected |
| --- | ---: | ---: | ---: |
| fix-5687 | 787 | 796 | 253 |
| fix-5619 | 784 | 786 | 542 |
| fix-5666 | 784 | 784 | 38 |
| fix-5683 | 782 | 783 | 110 |
| fix-5686 | 781 | 782 | 284 |

The inventory used is recorded in `<fix>.provenance.json` under `selection_inventory` (path, count and SHA-256). `validate_dynamic_selection.py` checks that `total_tests` equals its size. If no head inventory exists, the snapshot's own inventory is used instead and the result is `partial`; none of the five current outputs is in that state.

## Method

Coverage comes from the snapshot at the fix's **parent** when `revision-data/snapshots/<parent>/` exists. Otherwise it comes from the canonical snapshot at `0aa7ce69`, and the result is `partial` and selects the full suite. Changes come from `git diff --name-status -M base head`.

| Changed path | Handling |
| --- | --- |
| Modified `src/**.py` or `action/main.py` | Changed lines are mapped to their innermost function: removed lines via the base AST, added lines via the head AST. A test is selected when its recorded lines hit that function's body in the snapshot. Decorator and `def` lines aren't part of the body. Changes outside any body, and functions missing from the snapshot, use file-level coverage of the file. |
| Function cached with `lru_cache`, `cache` or `cached_property`, or any production function it calls by name, in any file | Full suite (`CACHED_FUNCTION_CHANGED` in the provenance). A cached body is recorded only for the test that fills the cache, so coverage would miss later tests. Import aliases, callbacks and dynamic dispatch are not followed |
| Function whose name is defined more than once in the file (overloads, property getter and setter) | File-level coverage of the file, because the name does not say which definition a test ran |
| Renamed source file | As modified, with the base and snapshot side read through the old path |
| Deleted source file | File-level coverage of the deleted file at the snapshot |
| Added source file, or file absent from the snapshot | Full suite, because there is no coverage history |
| Changed file or changed function that no test has recorded lines in | Full suite (`NO_COVERAGE_FOR_CHANGE`). It may run only at import time or in a subprocess, which per-test coverage cannot see |
| File moved to another category, such as from `src/` to `docs/` | Full suite (`CATEGORY_CHANGED`) |
| Changed or added test module `tests/**/test_*.py` | Every test in that module |
| Changed or added fixture under `tests/data/` | Tests whose pytest parameter equals the fixture's stem. If none: full suite when the head inventory is known, otherwise `partial` |
| Other files under `tests/` (conftest, helpers) | Full suite |
| `*.md`, `docs/`, `.github/` | Ignored, and recorded |
| Anything else (configuration, packaging, non-Python data in `src/`) | Full suite |

When the head inventory is known (`revision-data/inventories/<head>.txt`), tests present at head but not at base are selected, and tests deleted by the fix are recorded and not selected. The 8 tests without a trusted footprint are always included (shared rules in [../mapping.py](../mapping.py)).

### Other repositories

For a project other than Black, the source folders come from the snapshot (`production_scope`) and the generator is `m4-dynamic-selection/6`. No published result limits these rules, so they are stricter. These cases select the full suite instead:

| Change | Code |
| --- | --- |
| Any code outside function bodies: constants, imports, class attributes, signatures, new functions. Comments and layout do not count | `MODULE_LEVEL_CHANGE` |
| A function that also runs while modules are imported | `IMPORT_TIME_CODE` |
| A source file deleted, renamed or retyped, or one that does not parse | `SOURCE_FILE_MOVED`, `SOURCE_NOT_PARSED` |
| Anything under `tests/data/` | `TEST_DATA_CHANGED` |
| A test module that another test file refers to | `SHARED_TEST_MODULE` |

Only top-level `.md` and `.rst` files, `LICENSE`, `AUTHORS`, `docs/` and `.github/` are ignored. Tests whose coverage can't be trusted are found while collecting, not listed by hand: tests that start another process, and tests using a class, module or session fixture whose setup ran production code. They are always selected.

## Reason codes

A test keeps the first reason it receives, in this order. The trace keeps all evidence.

| Code | Meaning |
| --- | --- |
| `COVERED_CHANGED_CODE` | The test executed the body of a changed function |
| `COVERED_CHANGED_FILE` | File-level coverage of a changed file, with the cause in the trace |
| `CHANGED_TEST_FILE` | The test is in a test module the fix changed |
| `CHANGED_TEST_DATA` | The test is parametrised with a fixture the fix changed |
| `NEW_TEST_AT_HEAD` | The test exists at head but not at base |
| `NO_TRUSTED_FOOTPRINT` | Always included: its coverage can't be trusted (subprocess, Windows-only branch, docs or optional-config check) |
| `FULL_SUITE_FALLBACK` | Selected only because a change forced the full suite |

`CHANGED_TEST_FILE`, `CHANGED_TEST_DATA`, `NEW_TEST_AT_HEAD` and `FULL_SUITE_FALLBACK` are new values of the existing `reason` field. M3's `hybrid_selector.py` doesn't validate reason values, but M3 should confirm them ([contracts/m3-m4-hybrid-contract.md](../../../contracts/m3-m4-hybrid-contract.md)).

## Status

`selection_status` is `complete` only when the snapshot is at the base revision, the head inventory is known, and every changed fixture was resolved. Otherwise it is `partial`, `provenance.partial_reasons` lists the reasons, and **the full suite is selected** (`PARTIAL_EVIDENCE`), so a partial result is never a narrow selection. `provenance.known_limitations` repeats the limits that apply to every result. `fallback` is always `true`, because the mandatory fallback tests are always added. `fallback_reason` summarises every widening and caveat in text, and the provenance file has the same information structured.

Edge cases are covered by `python -m unittest discover -s dynamic-selection-tests -v` (run from `experiments/m4`), on synthetic Git repositories.
