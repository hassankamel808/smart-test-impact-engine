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

## Environment

Each revision image is built `FROM` the exact pinned M2 image `black-ref:0aa7ce6` (image ID in `m2-execution/docker/IMAGE_DIGEST.txt`). That keeps the base image digest, Python and every hash-locked dependency identical. Only `/app` is replaced with `git archive <sha>`, and Black is reinstalled editable without dependencies ([Dockerfile.revision](Dockerfile.revision)). Runs use the same container restrictions as M2 and `run_snapshot.sh`: no network, read-only root, 2 CPUs, 2 GB, non-root user.

**Recipe control.** Before any fix, the script rebuilds `0aa7ce69` with this recipe and requires its inventory to equal the 796-node canonical one. If it differs, the script stops (exit 71).

testmon is `pytest-testmon==2.4.2`, installed hash-locked with `--no-deps` ([../testmon/Dockerfile](../testmon/Dockerfile)). The parent run starts from empty state. The head run starts from a fresh copy of the parent's state, and its checksum is recorded. The IDs that actually run after testmon's deselection are written by [record_items.py](record_items.py). Every revision image reports the same Black version (`0.0.0+m4.revision`), because testmon treats a changed package version as a new environment and would rerun everything.

## How to run it (GitHub Codespaces)

Docker is needed. The Windows workstation can't run it: Windows 10 1909 is too old for Docker Desktop and has no WSL 2.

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

Exit codes: 69 missing tool, 70 testmon run error, 71 recipe control failed, 72 pinned image ID mismatch, 73 contract or selector unit tests failed.

## What is still not covered

- These snapshots are **structurally** validated. Strict (canonical) validation also needs the project leader's approval record to list each new snapshot ID (see `decisions/m4-snapshot-approval.md`).
- One testmon run per pair. Repeats would show testmon's own variability.
- Timings are from the Codespace host, not the Colima/Rosetta host used for `overhead-evidence/`. Don't mix the two in one table.
