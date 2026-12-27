# Common-Test Oracle Replay Specification (v2.0.0 — Reconciled With M2 Restricted Runner)

- **Status:** PROPOSED — awaiting Hassan's approval (**L-8**) and M2's canonical Docker execution (**Step 6 / M2-7**).
- **Updated:** `2026-12-27` (replaces v1.0.0 to resolve Audit Finding **C1**: reconciled directly with `m2-execution/security/run_restricted.sh`, `harness/run_selected.sh`, `harness/stage_revision.sh`, and `harness/in_container_select.sh` on `origin/main` @ `69c2bd8`).
- **Repository:** `psf/black` (pinned baseline `0aa7ce6926f097d06e348edf89937d3f770b37f1`).
- **Canonical base image:** `black-ref:0aa7ce6`, Image ID `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef`, Layer Fingerprint `5a6f9e3a00446ab914c6b8c331406f387bdd668f8d3454dd394b68dad02998db` (Python `3.12.16`, pytest `9.2.0`, Linux, serial).
- **Overlay manifest:** `m5_next/evidence_v2/oracle_spec/oracle_overlay_manifest.json` (all 10 overlaid `tests/` files SHA-256 locked and independently verified against exact Black head commits).

> **Critical separation:** M5's earlier **11 Windows pilot labels** came from a single reverse-fix replay on Windows / Python `3.15.2` using pinned-commit coverage. They are **NOT** canonical common-test oracle labels and are excluded from the five-revision A–D recall denominator.

---

## 1. Separated Team Responsibilities
- **M5 (Omar Mohey):** Oracle protocol, SHA-256 overlay manifest, strict automated run-provenance & outcome validation (`m5_next/tools/validate_oracle_replay.py` v2.0.0), and final fault-label ledgers (`fault_labels.json`).
- **M4 (Aly Tamer):** Frozen parent/fix SHAs, parent snapshots, provenance, and per-revision head inventories (`origin/m4-review-response` @ `1bbf2cc`).
- **M2 (Mohamed Gamal):** Controlled restricted Docker execution — **3 runs on the fixed head tree** and **3 runs on the base+head-test overlay tree** per fix — returning authenticated `meta.json`, `attempt_records.jsonl`, `junit.xml`, `pytest_stdout.log`, exit code, and `SHA256SUMS.txt`.
- **Hassan (Team Leader):** Formal approval of **L-8** (including explicit choice of **30 fresh runs** vs **27 runs + stdout waiver for `run-007..009`**).

---

## 2. Exact Five-Revision Overlay Table

| Fix | Base (buggy) SHA | Head (fixed) SHA | Head Inv | Production files (kept at base in overlay) | Overlaid `tests/` files from head (SHA-256 locked in `oracle_overlay_manifest.json`) |
|---|---|---|---:|---|---|
| `fix-5687` | `8f4a058eeb2c664ef1cc2847d3882fc4a82fe3fa` | `0aa7ce6926f097d06e348edf89937d3f770b37f1` | 796 | `src/black/strings.py` | `[A] tests/data/cases/docstring_doctest_custom_option.py` (`a8b21aca...`)<br>`[A] tests/data/cases/docstring_doctest_malformed.py` (`e8c520c9...`)<br>`[A] tests/data/cases/docstring_doctest_tabs.py` (`c4e39422...`)<br>`[A] tests/data/cases/docstring_doctest_whitespace.py` (`65a367d8...`)<br>`[M] tests/test_black.py` (`79fbbfa3...`) |
| `fix-5619` | `ca3def85254274624c2e3909c9e36f832bb0cd05` | `e6928088181fb55872fa9013383a4834002c20bf` | 786 | `src/black/__init__.py`, `src/black/linegen.py`, `src/black/mode.py` | `[A] tests/data/cases/preview_walrus_in_subscript_py310.py` (`6d5cae75...`)<br>`[A] tests/data/cases/preview_walrus_in_subscript_py38.py` (`8e88d92e...`) |
| `fix-5666` | `a2673740565ec4c29a265c74ea93a2e6da2db79b` | `4799e3405c070545855722647cbc965eb527b41e` | 784 | `src/black/trans.py` | `[M] tests/data/cases/preview_long_strings__regression.py` (`782e5d9a...`) |
| `fix-5683` | `4724f13b7c6e246fc015d809f14b3de605819496` | `cf3e0938971fc5cd0d71e7b696e86a6fb953332a` | 783 | `src/black/__init__.py` | `[M] tests/test_ipynb.py` (`6ebe3a33...`) |
| `fix-5686` | `57482969ff77a50188f7e29030bf5da37bcb6c5a` | `0b5c7a41467e4090a366afc4c2bae701e6ede31e` | 782 | `src/black/lines.py` | `[A] tests/data/cases/type_ignore_parenthesized_expression.py` (`7d6b6d20...`) |

*(All 5 fixes have identical `pyproject.toml` to the pinned commit `0aa7ce69...` and zero `conftest.py` changes.)*

---

## 3. Runnable Container Execution Path (Addressing Audit Finding C1)

`m2-execution/security/run_restricted.sh` hardcodes `black-ref:0aa7ce6`, checks `docker/IMAGE_DIGEST.txt`, and mounts ONLY `$PWD/runs/<run_id>:/out`. A host-side `git checkout` outside `runs/<run_id>` is **never visible** inside the container. Therefore, M2 MUST execute each oracle run using **one of the two verified container-locked methods below** (Method A is preferred because it reuses M2's exact audited `run_restricted.sh` + `stage_revision.sh` + `in_container_select.sh` mechanism with zero rebuilds):

### Method A (Preferred — M2 Native Staged-in-`/out` Pattern via `run_restricted.sh`, Zero Rebuilds)
Directly matches `m2-execution/harness/run_selected.sh` (`origin/main` @ `69c2bd8`):
1. **Stage the tree inside `runs/<run_id>/stage`** (never modifying `$BLACK_SRC`):
   - **Fixed-head run (`oracle-<fix>-head-r{1,2,3}`):**
     `TREE_PRE=$(bash harness/stage_revision.sh <head_sha> runs/<run_id>/stage)`
   - **Overlay run (`oracle-<fix>-overlay-r{1,2,3}`):**
     1. Stage clean base tree: `bash harness/stage_revision.sh <base_sha> runs/<run_id>/stage`
     2. Copy ONLY the exact `tests/` files for `<fix>` from `<head_sha>` via `git -C "$BLACK_SRC" show "<head_sha>:<path>" > "runs/<run_id>/stage/<path>"` (never touch `src/` or `pyproject.toml`).
     3. Verify **every overlaid file's SHA-256** equals `head_sha256` in `oracle_overlay_manifest.json` (abort non-zero on any mismatch).
     4. Recompute `TREE_PRE` across `runs/<run_id>/stage`.
2. **Collect inventory inside the exact pinned container** (`black-ref:0aa7ce6`, verified against `IMAGE_DIGEST.txt`):
   - Run through `security/run_restricted.sh runs/<run_id>` with `cd /out/stage && export PYTHONPATH=/out/stage/src`.
   - **Mandatory import guard (exit 81 on mismatch):** verify `python -c 'import black; print(black.__file__)'` equals `/out/stage/src/black/__init__.py` (proving staged base/head source is imported, NOT `/app/src/black`).
   - Run `pytest -p no:cacheprovider --collect-only -q` -> write `runs/<run_id>/inventory.txt` and verify `inventory_count` & `inventory_sha256` match M4's head inventory (`experiments/m4/revision-data/inventories/<head_sha>.txt`).
3. **Execute the full suite inside the exact restricted container** (using M2's exact pytest flags, NOT `--all`):
   - Command inside container:
     `pytest -p no:cacheprovider --junitxml=/out/junit.xml -q`
   - Capture stdout+stderr to `runs/<run_id>/pytest_stdout.log` and exact exit code `EXIT`.
   - Recompute `TREE_POST` on `runs/<run_id>/stage` (`staged_tree_modified` must be `false`).
   - Run `python3 harness/junit_to_records.py runs/<run_id> <repeat_index> --expected runs/<run_id>/inventory.txt`.

### Method B (Alternative — Disposable Overlay Image Derived `FROM black-ref:0aa7ce6`)
If M2 prefers an immutable `/app` image per tree instead of `/out/stage`:
1. Build a disposable image `FROM black-ref:0aa7ce6` replacing `/app` with the exact staged base+overlay (or head) tree and installing editable without changing dependencies (`--no-deps --no-build-isolation`).
2. Verify the derived image's `RootFS.Layers` starts with the exact 11 pinned layers of `black-ref:0aa7ce6` (matching `5a6f9e3a...`), record both `base_image_id` (`sha256:97ad1d4c...`) and `derived_image_id`, and verify every overlaid file's SHA-256 inside the container.
3. Run with the **exact same Docker restriction flags** (`--user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --network none --memory 2g --memory-swap 2g --cpus 2 --pids-limit 512 --read-only --tmpfs /tmp:rw,size=256m --pull=never`) and pytest command `pytest -p no:cacheprovider --junitxml=/out/junit.xml -q`.

---

## 4. 30 Fresh Runs vs. 27 New Runs (`fix-5687` Head Reuse)
- **Default recommendation: 30 fresh runs** (5 fixes × 2 trees × 3 repeats), so every single run has an identical `meta.json` (v4+), `junit.xml`, `attempt_records.jsonl`, `pytest_stdout.log`, and `inventory.txt` with zero waivers.
- **Time-saving option (27 new runs — requires explicit Hassan waiver):** Reuse M2's existing restricted `run-007`, `run-008`, and `run-009` as the 3 fixed-head runs for `fix-5687` (exact same `0aa7ce69...` commit, image `sha256:97ad1d4c...`, and restrictions). Because `run-007..009` do not contain `pytest_stdout.log`, Hassan must explicitly waive the missing stdout file for those 3 runs if 27 runs is chosen.

---

## 5. Required Per-Run Evidence Manifest (`meta.json`) Authenticated by `validate_oracle_replay.py` v2.0.0
Every run directory MUST contain `meta.json` with all fields below — M5's hardened `validate_oracle_replay.py` (v2.0.0) **rejects** any run set that fails authentication:
- `run_id`, `fix_id`, `tree_role` (`"overlay"` or `"head"`), `repeat_index` (`1..3`)
- `base_sha`, `head_sha`, `commit_sha` (`base_sha` for overlay, `head_sha` for head)
- `image_id` (`sha256:97ad1d4c...` for Method A; or `derived_image_id` + `base_image_id == sha256:97ad1d4c...` for Method B)
- `execution_mode`: `"restricted"` and `restrictions` string matching M2's flags
- `black_imported_from`: `"/out/stage/src/black/__init__.py"` (Method A) or `"/app/src/black/__init__.py"` (Method B)
- `pytest_command`: exact command executed (`pytest -p no:cacheprovider --junitxml=/out/junit.xml -q`)
- `pytest_exit_code`: integer (`0` required for fixed-head runs; `0` or `1` allowed for overlay runs — exit `2`/`3`/`4`/`5` = fatal collection/usage/internal error -> run set rejected!)
- `inventory_count` and `inventory_sha256` (must match M4's head inventory)
- `overlay_manifest_sha256` and `overlay_file_sha256s` (`{path: sha256}`, required on overlay runs; every entry verified against `oracle_overlay_manifest.json`)
- `staged_tree_modified`: `false` (Method A)
- `outputs`: `{ "attempt_records_sha256": "...", "junit_xml_sha256": "...", "stdout_log_sha256": "..." }` (verified against actual files on disk)

---

## 6. Fault-Label Rule & Mandatory Rejections
A `(base_sha, head_sha, test_id)` pair is labeled **`confirmed` fault-revealing** iff:
1. All `>= 3` overlay runs AND all `>= 3` fixed-head runs pass full `meta.json` provenance, image, restriction, inventory, overlay SHA-256, and exit-code authentication with **zero duplicate node IDs** (any duplicate node ID or collection/import error fails validation immediately);
2. `test_id` exists in the matching **head inventory**;
3. On **3/3 overlay runs**, `outcome == "failed"` (JUnit `<failure>`, **not** `<error>`);
4. On **3/3 fixed-head runs**, `outcome == "passed"`.

Every non-passing or anomalous test is recorded under `excluded_tests` (`pre_existing_failure`, `setup_or_collection_error`, `skipped`, `flaky_or_inconsistent`, `infrastructure_error`, `absent_from_head_inventory`).
