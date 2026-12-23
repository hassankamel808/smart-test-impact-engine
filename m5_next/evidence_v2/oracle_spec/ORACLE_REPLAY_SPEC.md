# Common-Test Oracle Replay Specification (P0.1 / Step 5)

- **Status:** PROPOSED — awaiting Hassan's approval (L-8) and M2's canonical Docker execution (M2-7).
- **Repository:** `psf/black` (pinned baseline `0aa7ce6926f097d06e348edf89937d3f770b37f1`).
- **Canonical container image digest:** `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` (`m2-execution/docker/IMAGE_DIGEST.txt`, Python 3.12.16, pytest 9.2.0, Linux, serial, restricted runner).
- **Overlay manifest:** `oracle_overlay_manifest.json` (exact parent/head SHAs and SHA-256 of every overlaid `tests/` file).

> **Critical separation:** M5's earlier **11 Windows pilot labels** came from a single reverse-fix replay on Windows / Python 3.15.2 using pinned-commit coverage. They are **NOT** canonical common-test oracle labels and are excluded from the five-revision A–D recall denominator.

## 1. Separated team responsibilities
- **M5 (Omar):** Oracle design, overlay manifest + file hashes, validation of M2's replay outputs, final fault-label ledger (`experiments/m5/fault_labels.json`).
- **M4 (Aly Tamer):** Verified parent/fix SHAs, parent snapshots, provenance, and per-revision inventories (`origin/m4-review-response` @ `1bbf2cca4c0b`).
- **M2 (Mohamed Gamal):** Controlled Docker execution in the restricted harness — **3 runs on the overlay tree** (`base` source + `head` test/fixture files) and **3 runs on the fixed head tree** — returning raw `attempt_records.jsonl`, `junit.xml`, stdout/stderr, exit codes, and `meta.json`.
- **Team Leader (Hassan):** Formal approval of the ground-truth method (L-8) and limitations.

## 2. Exact five-revision overlay table

| Fix | Base (buggy) SHA | Head (fixed) SHA | Production files (kept at base in overlay) | Overlaid `tests/` files from head |
|---|---|---|---|---|
| fix-5687 | `8f4a058eeb2c` | `0aa7ce6926f0` | `src/black/strings.py` | `[A] tests/data/cases/docstring_doctest_custom_option.py` (`a8b21acaafc1…`)<br>`[A] tests/data/cases/docstring_doctest_malformed.py` (`e8c520c92fde…`)<br>`[A] tests/data/cases/docstring_doctest_tabs.py` (`c4e39422c177…`)<br>`[A] tests/data/cases/docstring_doctest_whitespace.py` (`65a367d8ebf5…`)<br>`[M] tests/test_black.py` (`79fbbfa3908c…`) |
| fix-5619 | `ca3def852542` | `e6928088181f` | `src/black/__init__.py`, `src/black/linegen.py`, `src/black/mode.py` | `[A] tests/data/cases/preview_walrus_in_subscript_py310.py` (`6d5cae750e3e…`)<br>`[A] tests/data/cases/preview_walrus_in_subscript_py38.py` (`8e88d92e6d5d…`) |
| fix-5666 | `a2673740565e` | `4799e3405c07` | `src/black/trans.py` | `[M] tests/data/cases/preview_long_strings__regression.py` (`782e5d9a0e21…`) |
| fix-5683 | `4724f13b7c6e` | `cf3e0938971f` | `src/black/__init__.py` | `[M] tests/test_ipynb.py` (`6ebe3a33d65a…`) |
| fix-5686 | `57482969ff77` | `0b5c7a41467e` | `src/black/lines.py` | `[A] tests/data/cases/type_ignore_parenthesized_expression.py` (`7d6b6d20c7f9…`) |

## 3. Exact overlay construction & repeat protocol (per fix)
1. Checkout `head_sha` clean -> run full suite **3 times** in canonical restricted runner (`--all`, serial, no coverage): `oracle-<fix>-head-r1..r3`.
2. Checkout `base_sha` clean -> copy/overlay **only** the `tests/` files listed in `oracle_overlay_manifest.json` from `head_sha` (`git checkout <head_sha> -- <paths>`). Verify every overlaid file's SHA-256 matches `head_sha256` in `oracle_overlay_manifest.json`. Do NOT modify any `src/` or `pyproject.toml` file.
3. Run full suite **3 times** in the same canonical restricted runner: `oracle-<fix>-overlay-r1..r3`.
4. Note on `fix-5687`: `tests/test_black.py` is modified and 4 doctest fixture files are added, so overlay collection matches head inventory (796 tests, including `test_docstring_with_custom_doctest_option`). Verify exact collected test count matches `head_inventory_count` for all 5 fixes.

## 4. Fault-label rule & exclusions
A `(base_sha, head_sha, test_id)` pair is labeled **verified fault-revealing** if and only if:
- `test_id` exists in the matching **head inventory**;
- on **3/3 overlay runs** (`base` + head tests), `outcome == "failed"` (JUnit `<failure>`, **not** `<error>`);
- on **3/3 fixed-head runs**, `outcome == "passed"`;
- zero infrastructure, timeout, setup, or collection errors occurred for that test in any of the 6 runs.

Every other pair is explicitly classified and excluded from the recall denominator: `pre_existing_failure`, `setup_or_collection_error`, `skipped`, `flaky_or_inconsistent`, `infrastructure_error`, or `no_failing_test_on_overlay`.

## 5. Required return package from M2
For each of the 30 runs (5 fixes x 2 trees x 3 repeats): `attempt_records.jsonl`, `junit.xml`, `pytest_stdout.log`, exit code, `meta.json` (image digest, exact SHAs, overlay SHA-256 verification), and `SHA256SUMS.txt`.
