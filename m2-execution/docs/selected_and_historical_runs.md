# Selected-test and full-suite execution on a supplied commit (Member 2)

Status: implemented on branch `member-2-revision-runs` (commits `ec5595e` acquisition, `73de22f` both modes, plus this documentation); not merged. Section 9 states what was tested and how. "Code only" means the behavior was read from the scripts and never triggered.

Both modes run in the pinned image (`black-ref:0aa7ce6`) through `security/run_restricted.sh`. This work does not change `run_suite.sh`, `repeat_runs.sh`, `security/`, `docker/` or the nine reference runs.

## 1. Two modes

| | Selected mode | Full mode |
|---|---|---|
| Command | `bash harness/run_selected.sh <run_id> <tests_file> [--rev <sha>]` | `bash harness/run_selected.sh <run_id> --all --rev <sha>` |
| Test list | required: Member 3's node IDs | not used |
| Tests run | only the listed IDs | every test collected from the revision |
| List validation | the IDs must exist in the inventory of the revision being run | none needed |
| `selected_tests.txt` in the run folder | the list | the collected inventory |
| `run_scope` in `meta.json` | `selected` | `full` |

Without `--rev`, the source under test is the Black baked into the image (the pinned commit, `0aa7ce6926f097d06e348edf89937d3f770b37f1`). `--all` requires `--rev`; the pinned image's own full suite is `harness/run_suite.sh`. `--repo-url` is only valid together with `--rev`. `--allow-older` is accepted and does nothing (older commits are allowed by default).

## 2. Workflow

**Member 3** commits his change on top of the pinned commit and sends Member 2:
1. the full 40-character commit SHA (no branch, tag or abbreviation);
2. `test_list.txt`, one pytest node ID per line (selected mode only);
3. the clone URL of his fork, `https://github.com/<owner>/<repo>.git`, only if the commit is not in `psf/black`. A SHA does not identify a repository. The URL must be public.

**Member 2** runs, from `m2-execution/` in WSL or Linux with the exact image loaded (`docker/IMAGE_ARCHIVE.md`):

```bash
bash harness/run_selected.sh <id>-sel  <test_list.txt> --rev <sha> [--repo-url <url>]    # selected tests
bash harness/run_selected.sh <id>-full --all --rev <sha> [--repo-url <url>]              # the whole suite
python3 harness/junit_to_records.py runs/<run_id> 1 --expected runs/<run_id>/selected_tests.txt
python3 harness/check_selected_vs_reference.py runs/<id>-sel runs/<id>-full               # selected outcomes next to the full run on the same commit
```

If the run prints `WARNING: pyproject.toml differs from the pin`, do the manual compatibility check in `runs/<run_id>/compatibility_check.md` before trusting the results. The harness does not do or verify this check.

Not built: counting the tests that fail in the full run and are missing from the list. That was done once by hand (a few lines of Python), not as a script. Judging misses belongs to the evaluation (Member 5).

## 3. How the commit is obtained (`harness/acquire_revision.sh`)

- The commit goes into a private cache repository, `work/revisions` (git-ignored; override with `REVISION_CACHE`). The reference clone (`upstream/black`, `BLACK_SRC`) is not read for writing, not fetched into, and refused as a cache location.
- Order: the cache itself, then `https://github.com/psf/black.git`, then `--repo-url`. Only `https://github.com/<owner>/<repo>[.git]` is accepted.
- Safety measures: no template hooks (`git init --template=`), `core.hooksPath=/dev/null`, protocol restricted to https, no credential prompts, `fetch.fsckObjects`. Public repositories only.
- The pinned commit is fetched into the cache too, for the ancestry check. Each acquired commit gets a ref `refs/revisions/<sha>`, so garbage collection keeps it.
- A commit already in the cache is served from the cache even if the URL given is wrong.
- A missing, misspelled or private repository produces the same kind of error (GitHub asks for credentials and prompts are disabled).

## 4. Order of checks in `run_selected.sh`

Selected mode with `--rev`:
1. usage; run id (74); `runs/` not a symlink (75); `--rev` format (79);
2. list syntax (78);
3. acquisition: SHA format, URL, cache, fetch (79, 90, 92, 93), then **ancestry**. Unrelated or diverged history stops here with 91, before the image check, any run folder, staging, collection or Docker. An older commit (an ancestor of the pin) is accepted with a warning. A changed `pyproject.toml` is accepted with a warning;
4. image check (71, 72);
5. run folder (73), `acquisition.json`, and for a changed `pyproject.toml` also `pyproject.diff` and `compatibility_check.md`;
6. staging from the cache with `git archive` (`stage_revision.sh`), then a comparison of the staged file list with `git ls-tree` of the commit (79 on a difference; `git archive` applies the commit's own `.gitattributes`, for example `export-ignore`). Names are compared, not contents;
7. collection inside the container; the list is checked against that inventory (78); a collection failure stops the run (79);
8. the run; `meta.json` is written before the exit code is returned.

Full mode skips the list steps. Without `--rev` the image check comes first and the commit steps are skipped.

## 5. Exit codes

| Code | Meaning | Evidence |
|---|---|---|
| 0 to 5 | pytest's own exit code, saved in `meta.json` and then returned | 0 and 1 seen in real runs. 2 is only seen inside the collection step, where it becomes 79. 3, 4 and 5 never seen. |
| 64 | usage: missing list, `--all` without `--rev`, `--all` together with a list, `--repo-url` without `--rev`, empty `--rev`, unknown option, no Python | host tests (no Python: code only) |
| 71 | `docker/IMAGE_DIGEST.txt` missing | code only |
| 72 | image tag does not match the recorded image ID | host tests (docker replaced by a shim) |
| 73 | run folder already exists, never overwritten | host tests; real (`sel-11` run twice) |
| 74 | invalid run id | host tests |
| 75 | `runs/` is a symlink | code only in `run_selected.sh` (`run_restricted.sh`: `artifacts/negative_tests_wsl_full.md`) |
| 78 | invalid test list; an ID not in the revision's inventory; list file not found | syntax: host tests. Unknown ID: a real run with the previous version of the script, not repeated with this version. File not found: code only. |
| 79 | `--rev` not 40 lowercase hex; staged file list differs from the commit's tree; collection failed; no tests collected; any `stage_revision.sh` failure (symlink, layout, commit not in the cache) | format and file list: host tests and real runs. Collection failed: real run (`lab-full-brk`, pytest exit 2). The rest: code only. |
| 80 | a helper failed to run (list validator, acquisition report) | code only |
| 81 | wrong Black imported, or bad arguments, inside the container | unknown action: tested on the in-container script directly. Never triggered in a container. Only the final run step returns it (stored in `meta.json` as `pytest_exit_code`); in the collection step it becomes 79 (read from the code). |
| 90 | the commit could not be obtained | acquisition tests, host tests |
| 91 | not related to the pin (unrelated or diverged history) | real run (`lab-sel-unrel`), acquisition tests, host tests |
| 92 | invalid repository URL | acquisition tests, host tests |
| 93 | cache problem, or the ancestry or `pyproject.toml` comparison failed | acquisition tests only (not through `run_selected.sh`) |

Acquisition exit codes pass through `run_selected.sh` unchanged.

## 6. What a run keeps

`runs/<run_id>/` (git-ignored):
- all runs: `selected_tests.txt`, `in_container_select.sh`, `pytest_stdout.log` (its first line says which Black was imported), `junit.xml`, `meta.json`;
- revision runs also: `acquisition.json`, `acquire_stderr.log`, `stage/`, `stage.manifest.txt`, `tree_files.txt`, `stage_files.txt`, `collected_raw.txt`, `collect_stderr.log`, `inventory.txt`;
- if `pyproject.toml` differs: `pyproject.diff` and `compatibility_check.md` (an unfilled checklist).

Failed attempts keep their folder.

`meta.json` (`meta_version` 5): `run_scope`, `run_id`, `commit_sha`, `pinned_commit`, `revision_source` (`image` or `staged`), `acquisition` (the report, or null), `pyproject_changed` and, when true, `pyproject_warning`, `manual_compatibility_check_required` and `compatibility_check_file`; `image_tag`, `image_id`, `expected_image_id`, `started_at`, `finished_at`, `pytest_exit_code`, `pytest_command`, `tests_in_run`, `tests_file_sha256`, `selected_tests_count` and `selected_tests_sha256` (both null for a full run), `inventory_sha256`, `in_container_script_sha256`, the staged tree hashes before and after the run and `staged_tree_modified`, `execution_mode`, `runner`, `restrictions`, Docker versions, `host_platform`.
`pyproject_changed` appears twice: at the top level and inside `acquisition`. Compared with `meta_version` 4: `run_kind` is gone, `run_scope` is new.
Not recorded: Python and pytest versions.

`acquisition.json`: `report_version`, `sha`, `pin`, `pin_overridden`, `source` (`official`, `fork` or `cache`), `url` (empty when served from the cache, from the code), `relation` (`descendant`, `older`), `commits_between`, `pyproject_changed`, `pyproject_diff_sha256`, `cache`, `acquired_at`, `git_version`.

## 7. Records

`junit_to_records.py` is unchanged and writes schema 1.0.0 records. The records do **not** carry the scope (`selected` or `full`); it is only in `meta.json`. `config.extra_flags` is unchanged. Adding a scope field or tag needs Member 5's agreement, which has not been asked.
For a full run `--expected runs/<id>/selected_tests.txt` is the collected inventory, so a test with no result becomes `missing`, never `passed`.

## 8. Limits

- A commit that exists only in a fork has not been tested against a real fork. The fork path was tested only with local repositories behind a URL rewrite (section 9).
- `source: cache` is reported for older commits, because they arrive together with the pin's history.
- Diverged history (shares history with the pin but is neither an ancestor nor a descendant) is refused like unrelated history.
- A changed `pyproject.toml` is only warned about. The compatibility check is manual, and nothing verifies that it was done. The harness does not compare `requires-python` with the image's Python (3.12), and records no Python or pytest versions.
- The staged file list check compares names, not contents.
- The image holds the dependencies locked for the pin. A revision with different test dependencies may fail or pass for the wrong reasons.
- Results of different commits are not comparable test by test. A selected run alone does not show what a change breaks; compare it with the full run on the same commit.
- Running one revision's tests against another revision's source is not built.
- The host needs network access for the first fetch. The cache grows; there is no cleanup.
- After the first Docker container run from the Windows drive, the shell's current directory stops resolving. The script prints `CWD BROKEN after: <step>` and runs Python from the project root; the cause is not known. Fix: `cd` into `m2-execution/` again.
- On WSL's own filesystem, the container (uid 10001) could not write `junit.xml` into a run folder owned by the host user (observed twice, in a copy of the project, with another version of the script; not re-tested on this branch). The runs here were all made from the Windows drive.
- Staged runs on the Windows drive were slower than image-mode runs (about 98 to 107 s against 83 to 89 s for the pin's suite; `real-full-old`: 103.35 s for 784 tests). The cause was not investigated.
- Only public repositories are fetched, and only team-owned code is meant to run. Staged source runs only inside the restricted container.

## 9. What was tested

Suites you can re-run, from `m2-execution/`:

| Command | Checks | What it proves |
|---|---|---|
| `bash harness/test_acquire_revision.sh` | 73 passed, 0 failed | acquisition, ancestry, pyproject warning, fork URL, input validation, cache safety, reference clone untouched. Local repositories only, no network. |
| `bash harness/test_run_selected_host.sh` | 57 passed, 0 failed | argument handling, the order of the checks, refusals before any container, the file-list check, the in-container unknown action. `docker` is a shim; no container starts. It cannot show a run result. |
| `python3 harness/test_validate_test_list.py` | 17 passed, 0 failed | list syntax |

Real runs (Docker, restricted mode, Windows drive under WSL; pin = `0aa7ce6`). "Lab" runs used local repositories behind a URL rewrite (the commits exist only on this machine; no run folders are committed):

| Run | Commit | Result |
|---|---|---|
| `sel-11` (real, image mode) | pin | exit 0, 6 passed, 1 skipped; 0 differ from `run-007`; `run_scope: selected`, `revision_source: image`; running it again gave exit 73 |
| `lab-sel-pin`, `lab-sel-ok`, `lab-sel-old`, `lab-sel-pyp` | pin; pin + 1 harmless commit (`a2367f8`); `4799e34` (5 before the pin); pin + 1 commit changing `pyproject.toml` (`3a64e98`) | exit 0, 6 passed, 1 skipped each; the last two print the pyproject warning and write `compatibility_check.md`; `lab-sel-pyp`'s `meta.json` has `pyproject_changed: true` |
| `lab-full-pin` | pin | exit 0, 793 passed, 3 skipped, 796 records; 0 differ from `run-007` |
| `lab-full-ok` | `a2367f8` | exit 0, 793 passed, 3 skipped; `run_scope: full`, `tests_in_run: 796` |
| `lab-sel-fail`, `lab-full-fail` | pin + 1 commit changing `DEFAULT_LINE_LENGTH` 88 to 87 (`877d867`) | exit 1; 1 failed in the 7-test list; 24 failed, 769 passed, 3 skipped in the full run |
| `lab-full-brk` | pin + a test file with a syntax error (`582a5b8`) | exit 79, "collection failed (exit 2)", no results |
| `lab-sel-ign` | pin + `export-ignore` for `tests/test_trans.py` (`49a530e`) | exit 79; the message shows `tests/test_trans.py` missing from the staged files |
| `lab-sel-unrel` | a commit with unrelated history (`c14f020`) | exit 91; no run folder; no container started |
| `real-full-old` (real) | `4799e34`, 5 commits before the pin, from the real repository | exit 0, 784 tests: 781 passed, 3 skipped, 61 subtests passed in 103.35 s; 784 records, none missing; `pyproject.toml` warning (one `myst-parser` pin in the `docs` group) |

Other checks: with one result removed from a copy of `lab-full-ok`'s `junit.xml`, the records contain 1 `missing` and the reconciliation reports "inventory IDs with no JUnit case" (not clean). The reference clone (`~/black`) was clean and at the pin after every sequence. `git diff` against `origin/main` shows no change in `docker/`, `security/`, `run_suite.sh` or `run-001`, `run-007`, `run-009`.

Earlier demonstrations of selected runs on the pin and on `4799e34` (7 tests, previous version of the script): `artifacts/selected/` (`sel-1`, `sel-2`, `sel-5`; `sel-3` and `sel-4` failed attempts).

Not tested: a real fork-only commit, exit 71, 75, 80, 81 in a container, exit 93 through `run_selected.sh`, a test ID missing from a revision's inventory with this version of the script, Python and pytest versions (not recorded).