# Revision pipeline: parent snapshots, per-revision inventories and testmon

This produces the historical inputs the selectors need for each Stage D fix (`stage-d-handoff/fix_shas.csv`):

| Output | Path in `experiments/m4/revision-data/` |
| --- | --- |
| Image per revision (tag, image ID, base image ID) | `images.csv` |
| Collect-only inventory per parent and head | `inventories/<sha>.txt` |
| Coverage snapshot at each **parent** (v2 manifest, structurally validated) | `snapshots/<parent sha>/` |
| Mapping status and mandatory fallback for that snapshot (`mapping.py` rules) | `snapshots/<parent sha>/mapping-status.csv` |
| testmon: fresh full run at parent, then head with a copy of that state | `testmon/<fix>/{base,head}/` |
| Logs | `logs/` |

The script then regenerates `dynamic-selection/` and `stage-d-handoff/` from these files and validates them. A fix becomes `selection_status: complete` when its parent snapshot and head inventory exist.

## Any other base/head pair

```bash
python experiments/m4/revision-pipeline/run_revision.py --repo /path/to/clone --base BASE_SHA --commit HEAD_SHA
# Black only, the same through the shell script (uses BLACK_CLONE, or clones Black):
bash experiments/m4/revision-pipeline/run_revisions.sh --base BASE_SHA --head HEAD_SHA
```

No CSV or Python edit is needed. Output goes to `experiments/m4/pairs/<project>/<base 12>-<head 12>/`, which holds the same `revision-data/`, `dynamic-selection/` and `stage-d-handoff/` folders as the five fixes, for this pair only. The historical folders are never written. `pairs/` is ignored by Git because each Black pair is about 120 MB; use `git add -f` to publish one.

- **Name:** `fix-<PR number>` when Base is Head's only parent and Head's subject ends with `(#1234)`. Otherwise `fix-<number>`, calculated from both SHAs, so the same pair always gets the same name.
- **Optional checks:** `--base-inventory FILE` and `--head-inventory FILE` give the pytest node IDs expected at each commit. The pipeline still collects both inventories itself and stops if they differ.
- **Never partial:** evidence is collected in `pairs/.incomplete/`. It is moved into place only when every step succeeds, and moved back if generation or validation fails. `revision-data/SHA256SUMS` is written last, so a pair without it is unfinished. There is no fallback to another revision's snapshot.
- **Columns named "parent":** in `fix_shas.csv` and `selection-summary.csv`, "parent" means the supplied Base, even when it is not Head's direct parent.
- **Differences from the five fixes:** `generator` is `m4-dynamic-selection/5`, `upstream_pr` is empty when Head's subject has no PR number, and `revision-data/` also has `image-lineage.csv`. For the five fixes that check is in `head-verification/`.

The run stops, with nothing published, when a test fails at Base, or a revision does not install or collect with the environment's dependencies.

### Repositories other than Black

The project must be Python, use pytest, install with pip, and keep its tests in a top-level `tests/` folder (the output format requires `tests/...` IDs). Anything else stops with an error before Docker starts.

- **Environment:** [Dockerfile.environment](Dockerfile.environment) starts from the same pinned Python 3.12 image that M2 used and installs the **head** revision's own test dependencies ([install_environment.py](install_environment.py)): extras or dependency groups named `test`, `tests` or `testing`, and the usual requirements files; `dev` only when there are none. Both revisions are then built from that one image ([Dockerfile.project](Dockerfile.project)). The exact packages are in the snapshot's `dependency-freeze.txt`, and the build log is `logs/environment-build.log`.
- **Production code:** `src/` when it holds Python, otherwise top-level packages and modules, excluding folders such as `docs`, `examples` and `scripts`. It is recorded as `production_scope`. Any other changed file selects the full suite.
- **pytest options:** the project's `addopts` are dropped, because options such as `--cov` or `-n` would change what is measured. Only `tests/` is run.
- **Selection rules:** stricter than for Black; see "Other repositories" in [../dynamic-selection/README.md](../dynamic-selection/README.md).
- **Same files, plus:** `coverage-gaps.json` in the snapshot (tests whose coverage can't be trusted and lines run at import time), and build logs. The snapshot's `pyproject.toml` is the Coverage.py configuration used, not the project's file.
- **Not supported:** projects that need a compiler, system packages, a database, network access or another Python version. Tests run offline, read-only, with 2 CPUs and 2 GB.
- **Trust:** building runs the project's own code with network access. Use only repositories you trust.

If containers have no DNS on your machine, set `M4_BUILD_NETWORK=host`; it affects image builds only.

## Environment

Each revision image is built `FROM` the exact pinned M2 image `black-ref:0aa7ce6` (image ID in `m2-execution/docker/IMAGE_DIGEST.txt`). That keeps the base image digest, Python and every hash-locked dependency identical. Only `/app` is replaced with `git archive <sha>`, and Black is reinstalled editable without dependencies ([Dockerfile.revision](Dockerfile.revision)). Runs use the same container restrictions as M2 and `run_snapshot.sh`: no network, read-only root, 2 CPUs, 2 GB, non-root user.

**Recipe control.** Before any fix, the script rebuilds `0aa7ce69` with this recipe and requires its inventory to equal the 796-node canonical one. If it differs, the script stops (exit 71).

testmon is `pytest-testmon==2.4.2`, installed hash-locked with `--no-deps` ([../testmon/Dockerfile](../testmon/Dockerfile)). The parent run starts from empty state. The head run starts from a fresh copy of the parent's state, and its checksum is recorded. The IDs that actually run after testmon's deselection are written by [record_items.py](record_items.py). Every revision image reports the same Black version (`0.0.0+m4.revision`), because testmon treats a changed package version as a new environment and would rerun everything.

## How to run it (GitHub Codespaces)

Docker on Linux is needed. It also runs on Windows inside WSL 2; set `M4_BUILD_NETWORK=host` if containers there have no DNS.

1. On GitHub, open this repository and switch to this branch. Choose **Code → Codespaces → ⋯ → New with options**.
2. Under **Dev container configuration**, choose **M4 revision pipeline (Docker)**, with a 4-core machine. Create the Codespace.
3. In the Codespace terminal, run:
   ```bash
   bash experiments/m4/revision-pipeline/run_revisions.sh
   ```
   To try one fix first: `--only fix-5666`. To skip testmon: `--skip-testmon`. A rerun resumes where it stopped.
4. Expect roughly 10–15 minutes per fix. Most of that is one full suite under coverage per parent plus two testmon runs.
5. Review and commit:
   ```bash
   git status experiments/m4
   git add experiments/m4/revision-data experiments/m4/dynamic-selection experiments/m4/stage-d-handoff
   git commit -m "M4 parent-revision snapshots, inventories and testmon runs"
   git push
   ```

Exit codes: 69 missing tool, 70 testmon run error, 71 recipe control failed, 72 pinned image ID mismatch, 73 contract or selector unit tests failed, 77 a project's image could not be built, 78 image lineage check failed. For a supplied pair also: 64 usage, 65 invalid commit or incomplete evidence, 74 output already exists, 75 validation failed.

## What is still not covered

- Black only: a change to module-level code (such as a constant) in a file that some tests cover selects only the tests that cover that file. Tests that use the value through another module can be missed. Files and functions with no recorded coverage at all select the full suite.
- These snapshots are **structurally** validated. Strict (canonical) validation also needs the project leader's approval record to list each new snapshot ID (see `decisions/m4-snapshot-approval.md`).
- One testmon run per pair. Repeats would show testmon's own variability.
- Timings are from the Codespace host, not the Colima/Rosetta host used for `overhead-evidence/`. Don't mix the two in one table.
