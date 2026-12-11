# Dynamic test selection (function-level coverage)

This is M4's input to the Hybrid. Every file uses `selection_method: "COVERAGE"`; the path-based selector is not included. Regenerate with `python experiments/m4/dynamic_selection.py PATH_TO_BLACK_CLONE`.

## Output

- One file per revision: `experiments/m4/dynamic-selection/<fix_id>.json`. The five files are `fix-5687.json`, `fix-5619.json`, `fix-5666.json`, `fix-5683.json` and `fix-5686.json`. Base and head SHAs are listed in [summary.csv](summary.csv) and [../stage-d-handoff/fix_shas.csv](../stage-d-handoff/fix_shas.csv).
- Format: the agreed Hybrid format, with no added or renamed keys, written down as [dynamic-selection.schema.json](dynamic-selection.schema.json).
- `test_id` is the exact pytest node ID, for example `tests/test_black.py::BlackTestCase::test_code_option`. Use it with `pytest` as is. `test_file` is the part before the first `::`, and `test_name` is the last `::` segment.

## Method

1. Changed lines in `src/**.py` and `action/main.py` come from `git diff -U0 base head`. Each changed line is mapped to its innermost enclosing function. Removed lines use the base file's AST and added lines use the head file's AST.
2. Each changed function is found by qualified name (for example `StringParenStripper.do_match`) in the snapshot revision. A test is selected when its recorded per-test lines hit that function's body. Decorator and `def` lines are excluded, because they run at import time.

## Reason codes

| Code | Meaning |
| --- | --- |
| `COVERED_CHANGED_CODE` | The test executed the body of a changed function. |
| `COVERED_CHANGED_FILE` | A change was outside any function (module or class body), or the function was missing from the snapshot. Any test that executed that file is selected. Used only for `src/black/mode.py` in fix 5619, where the `Feature` enum body changed. |
| `NO_TRUSTED_FOOTPRINT` | This test is always included because its coverage can't be trusted: subprocess, Windows-only branch, docs or optional-config check. These are the same 8 tests every time. |

## Status

- `fallback` is always `true`, because the 8 `NO_TRUSTED_FOOTPRINT` tests are always added.
- `fallback_reason` lists every widening and every completeness caveat, separated by `; `.
- All five revisions are `partial`, because:
  - Footprints come from the canonical snapshot at `0aa7ce69` (fix 5687's head), not from each base revision. For fixes 5619, 5666, 5683 and 5686 that snapshot is later than the base.
  - Each fix changes test files. New tests created by those changes at head can't be selected unless they already exist in the snapshot's 796-test inventory.

A file becomes `complete` once it is regenerated against a coverage snapshot taken at its own base revision.

The table shows how many tests each fix selects, out of 796.

| Fix | Selected | Changed code | Changed file | No footprint |
| --- | ---: | ---: | ---: | ---: |
| fix-5687 | 33 | 25 | 0 | 8 |
| fix-5619 | 552 | 517 | 27 | 8 |
| fix-5666 | 39 | 31 | 0 | 8 |
| fix-5683 | 99 | 91 | 0 | 8 |
| fix-5686 | 285 | 277 | 0 | 8 |

Each fix's upstream regression tests are selected wherever they exist in the snapshot inventory.
