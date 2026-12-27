# BugsInPy pilot - corrected (trigger-level)

> **Validity limitation.** Every reproduction below depends on a harness workaround. The original `bugsinpy-compile` run did not create `_black_version.py` (its editable install of `black` fails), so the runner wrote a one-line `_black_version.py` after compilation. These are successful reproductions **with a documented harness workaround**, not unmodified BugsInPy installations.

> **Scope.** This is a separate, supplementary benchmark: older Black versions, Python 3.8.3, and trigger-specific tests. Its labels must not be combined with the Stage D full-suite reverse-fix labels as if produced by one protocol.

## Result

- Bugs: **10**; bug-level reproduced with at least one valid trigger test: **10**
- Trigger tests: **11**; by status: fixture_error 1, valid_reproduction 10
- Workaround applied in 10 of 10 attempts

## Corrections to the original pilot register

- **black-6**: reproduced, but only 1 of 2 trigger tests are valid

## Trigger-level status

| bug | trigger test | buggy runs | fixed runs | status | failure kind | error signature |
|---|---|---|---|---|---|---|
| 1 | test_works_in_mono_process_only_environment | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:invokeBlack |
| 4 | test_beginning_backslash | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:assertFormatEqual |
| 6 | test_async_as_identifier | fixture_missing,fixture_missing,fixture_missing | pass,pass,pass | **fixture_error** | fixture_missing | FileNotFoundError@/home/omarmohey/pilot/work/black-6/v0/black/tests/data/async_as_identifier.py |
| 6 | test_python37 | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:invokeBlack |
| 7 | test_tuple_assign | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:assertFormatEqual |
| 10 | test_comment_indentation | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:assertFormatEqual |
| 12 | test_bracket_match | product_exception,product_exception,product_exception | pass,pass,pass | **valid_reproduction** | product_exception | KeyError@black.py:mark |
| 15 | test_fmtonoff2 | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:assertFormatEqual |
| 16 | test_symlink_out_of_root_directory | product_exception,product_exception,product_exception | pass,pass,pass | **valid_reproduction** | product_exception | ValueError@black.py:gen_python_files_in_dir |
| 20 | test_expression_diff | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:test_expression_diff |
| 23 | test_python2 | assertion,assertion,assertion | pass,pass,pass | **valid_reproduction** | assertion | AssertionError@test_black.py:assertFormatEqual |

## Bug-level register

| bug | commits (buggy / fixed) | original | corrected | valid trigger test(s) | setup s |
|---|---|---|---|---|---|
| 1 | 26c9465a22 / c0a7582e3d | yes | reproduced | tests/test_black.py::BlackTestCase::test_works_in_mono_process_only_environment | 1027.776 |
| 4 | 65ea568e33 / c7495b9aa0 | yes | reproduced | tests/test_black.py::BlackTestCase::test_beginning_backslash | 817.896 |
| 6 | 8c8adedc2a / f8617f975d | yes | reproduced | tests/test_black.py::BlackTestCase::test_python37 | 735.84 |
| 7 | 18119d3846 / de806405d2 | yes | reproduced | tests/test_black.py::BlackTestCase::test_tuple_assign | 759.602 |
| 10 | f6643c4f0c / 66aa676278 | yes | reproduced | tests/test_black.py::BlackTestCase::test_comment_indentation | 989.752 |
| 12 | 8b340e2102 / b53cb94743 | yes | reproduced | tests/test_black.py::BlackTestCase::test_bracket_match | 976.53 |
| 15 | 8a8c58252c / df2ae3bbe6 | yes | reproduced | tests/test_black.py::BlackTestCase::test_fmtonoff2 | 932.27 |
| 16 | fb34c9e195 / 42a3fe5331 | yes | reproduced | tests/test_black.py::BlackTestCase::test_symlink_out_of_root_directory | 923.477 |
| 20 | 2e52a2b3ec / 06e95b1e9b | yes | reproduced | tests/test_black.py::BlackTestCase::test_expression_diff | 989.518 |
| 23 | 8de552eb4f / 6316e293ac | yes | reproduced | tests/test_black.py::BlackTestCase::test_python2 | 971.106 |

## Class definitions

- **assertion**: the test's own assertion failed (a genuine fault-revealing failure).
- **product_exception**: an exception raised inside Black's code (for example KeyError, ValueError). Genuine, but kept distinct from assertions.
- **fixture_missing**: a test data file is missing (for example `tests/data/...`). A harness/fixture error, never an independently reproduced fault.
- **import_error / environment_error / timeout**: the test could not run properly. Not a fault signal.
- **test_exception**: an exception raised in the test code itself; not counted as valid.
- **valid_reproduction** requires every buggy repeat to be assertion or product_exception **and** every fixed repeat to pass.

## Provenance

- Script: `bugsinpy_correct.py` version 1.0.0; command: `python bugsinpy_correct.py --results C:\Users\iTECH\stie-m5-upload\m5_next\evidence_v2\bugsinpy\raw --out C:\Users\iTECH\stie-m5-upload\m5_next\evidence_v2\bugsinpy`
- Generated: 2026-12-27T14:18:12+00:00
- Input attempt files (sha256, first 16 characters): attempt-black-1.json 5d3e821f6ae2751f, attempt-black-4.json f918da61415a01fb, attempt-black-6.json e4636dd38b2163f6, attempt-black-7.json 6394b4df25ed6104, attempt-black-10.json 5ac21130afa20686, attempt-black-12.json 9f0b39f8481ad991, attempt-black-15.json 7272d9d5469da11d, attempt-black-16.json 0a2cdf3e81fb21ab, attempt-black-20.json f32a2bd74db61bb2, attempt-black-23.json 70167a11f005dee4
