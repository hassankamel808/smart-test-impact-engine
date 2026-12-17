# Selected-test and historical-revision execution (Member 2)

Runs explicit pytest node IDs, optionally on a historical Black revision, through the same restricted container as the full-suite runs.
The full-suite runner (`run_suite.sh`, `repeat_runs.sh`), the restricted runner (`security/run_restricted.sh`) and `docker/` are unchanged by this work (`git diff` against `main` is empty).

## Intended use

A change is made on top of the pinned Black commit (for example by Member 3's static analysis work). The tests selected for that change are run on the changed source in the restricted container, and the outcomes, durations, logs and exit status are stored as attempt records. Whether the selection is good is judged by the evaluation (Member 5), not by this harness.

## Invocation

```bash
# from m2-execution/, in WSL or Linux, with the exact image loaded (docker/IMAGE_ARCHIVE.md)
bash harness/run_selected.sh <run_id> <tests_file> [--rev <40-hex-sha>]
```

- Without `--rev`: Black as baked into the image (pinned commit `0aa7ce6...`).
- With `--rev`: that revision, staged on the host from the reference clone (`BLACK_SRC`, default `upstream/black`).

Records and checks (the selected list replaces the full inventory):

```bash
python3 harness/junit_to_records.py runs/<run_id> 1 --expected runs/<run_id>/selected_tests.txt
python3 harness/reconcile_run.py runs/<run_id>/selected_tests.txt artifacts/<report>.md runs/<run_id>
python3 harness/check_selected_vs_reference.py runs/<run_id> artifacts/run-007     # same-code runs only
```

## Test list format and validation

One pytest node ID per line, for example `tests/test_format.py::test_simple_format[expression1]`.
`harness/validate_test_list.py` rejects the list (exit 78, every problem printed) if it has: an empty file, a blank line, a duplicate, leading or trailing whitespace, a line starting with `-`, `@` or `#`, a control or NUL character, CR line endings, a line over 500 characters, more than 5000 IDs, a missing `::`, or an absolute, backslash, `..` or non-`.py` path. Every ID must also exist in the inventory of the revision being run: `artifacts/inventory/expected_tests.txt` for the pinned image, or the inventory collected inside the container for a staged revision (`runs/<run_id>/inventory.txt`).
The list is copied into the run folder and read inside the container with `mapfile`, so no ID is interpreted by a shell. Its SHA-256 and count are stored in `meta.json`. The validator has its own unit cases (`harness/test_validate_test_list.py`, 17 cases, all passing).

## Exit codes

| Code | Meaning |
|---|---|
| 0 to 5 | pytest's own exit code, saved in `meta.json` and then returned |
| 64 | usage error |
| 71 | `docker/IMAGE_DIGEST.txt` missing |
| 72 | image tag does not match the recorded image ID |
| 73 | run folder already exists (never overwritten) |
| 74 | invalid run id |
| 75 | `runs/` is a symlink |
| 78 | invalid test list (syntax, or an ID not in the inventory) |
| 79 | revision problem: bad SHA, commit not in the clone, clone not the root of its own repository, symlinks in the tree, unsupported layout, collection failed |
| 80 | the validator itself crashed (not a list problem) |
| 81 | Black was not imported from the expected source (checked inside the container; stored as `pytest_exit_code`) |

## What a run keeps

`runs/<run_id>/`: `selected_tests.txt`, `in_container_select.sh`, `pytest_stdout.log` (includes the "black imported from" line), `junit.xml`, `meta.json` (exit code, start and end, hashes, Docker and host versions, restrictions), and for staged runs `stage.manifest.txt`, `inventory.txt` and `stage/`. Durations are in `attempt_records.jsonl` (`duration_s`). A failed attempt keeps its folder; nothing is retried or overwritten.

## Safe historical-revision staging

| Rule | How |
|---|---|
| Only a full 40-character SHA | No branch or tag names, so the revision cannot move |
| The commit must exist in the reference clone | `git cat-file -e`; fetch it there first |
| The reference clone is never changed | `git archive` is used, so there is no checkout; the clone stays at the pin (checked after the runs) |
| The clone must be the root of its own repository | A subfolder of another repository is refused (exit 79) |
| No git metadata, hooks or config enter the run | The archive has no `.git` |
| No symlinks | A tree that contains any is refused (exit 79) |
| Layout check | `pyproject.toml`, `src/black/__init__.py` and `tests/` must exist |
| Version file | `src/_black_version.py` is generated (`0.0.0+staged.<sha7>`); it is not in git |
| Tree hash | Hashed after staging and after the run; `staged_tree_modified` in `meta.json` says if the run changed the tree |
| The staged source is used | `PYTHONPATH=/out/stage/src`; the container checks `black.__file__` before running (exit 81 otherwise) |
| Same restrictions as every other run | non-root, no capabilities, no network, read-only root, limits, `--pull=never`, image ID checked |
| Output only under `runs/<run_id>` | Same path rules as the restricted runner |

## Demonstration (all on the pinned image `sha256:97ad1d4c...3274ef`, restricted mode)

All runs use `artifacts/selected/smoke_tests.txt` (7 IDs, one of them a skipped test).

| Run | Code under test | Result |
|---|---|---|
| `sel-1` | Black baked into the image (pin `0aa7ce6`) | exit 0, 6 passed, 1 skipped, 3.72 s; records match the full-suite reference `run-007` for all 7 tests |
| `sel-2` | the pin, staged with `git archive` | exit 0, same outcomes as `sel-1`; staged tree hash identical before and after the run |
| `sel-5` | revision `4799e34`, 5 commits before the pin, staged | exit 0, 6 passed, 1 skipped, 5.96 s; staged tree hash identical before and after; log shows Black imported from `/out/stage/src` |
| `sel-3`, `sel-4` | the same revision as `sel-5` | failed attempts, kept (see Known issue) |

Notes:
- The same-outcome comparison of `sel-5` with `sel-1` is not a comparison of the two revisions, because they ran different code.
- The older revision has 784 tests (the pin has 796). All 7 smoke IDs exist in it.
- That revision's `pyproject.toml` differs from the pin by one line, in the `docs` dependency group (`myst-parser`), which the image does not install. The manifest flags any difference, whether relevant or not.
- Durations are not comparable across modes: `test_simple_format[expression1]` took 2.58 s from the image, 4.16 s staged at the pin and 3.79 s staged at the older revision. The cause was not investigated.
- Refusals tested through the real script: bad run id (74), a list with an option-like line (78, no folder created), an unknown test ID (78), `--rev main` (79), an unknown SHA (79), an existing run folder (73).

## Known issue: Python crash on the host

On runs from `/mnt/c` under WSL, the validator's Python process crashed at startup (`FileNotFoundError` in its current-directory lookup) in the validation step that follows collection from the older revision. This happened twice (`sel-3`: reported as exit 78 by the first version of the script, which labelled every validator failure as an invalid list; `sel-4`: exit 80), and not for the pinned revision (`sel-1`, `sel-2`).
The cause was not established. `run_selected.sh` now runs Python from the project root and prints `CWD BROKEN after: <step>` when the shell's directory stops resolving. `sel-5` ran with this workaround and printed that line once, before validation, and finished normally. Whether a Linux filesystem avoids the problem was not tested.

## Limits

- The image holds the dependencies locked for `0aa7ce6`. A revision whose test dependencies differ may not run here. Supporting such a revision would need its own image, which is a new environment and a team decision.
- A staged revision runs its own tests with its own source. A regression test that exists only in the fixed revision cannot be selected for the buggy revision. Running the fixed tests against the buggy source would need a `--tests-rev` option; it is not built.
- There is no full-suite run on a staged revision yet, so a selected run alone cannot show which tests the change breaks. That needs an `--all` mode, not built.
- The staged source sits in the writable `/out` mount, so hostile code could change it during a run. The tree hash after the run reveals this. It adds to the documented residual risk of `/out`.
- Selected-run records use the same `config` as full runs, so a record alone does not say that the run was partial. Use `meta.json` (`run_kind: selected`, `selected_tests_count`), or ask Member 5 for a field.
- Only team-owned code (psf/black at commits in the reference clone) is run. The staging and run steps were tested in WSL only.