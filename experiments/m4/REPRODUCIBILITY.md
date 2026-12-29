# M4 reproducibility package

This answers leader review 1, section 15. Everything below was run on **2026-12-19**, from a clean clone of `m4-review-response`, in a GitHub Codespace. It used no state from earlier local runs.

## 1. Identity

| Item | Value |
| --- | --- |
| Repository commit the pipeline ran from | `3aeed222eda00b755982fad37decf11226e7a301` (recorded at the top of [pipeline.log](revision-data/logs/pipeline.log)). The scripts added afterwards are the edge-case tests, the head full-suite runner and the integration demo. |
| Host | GitHub Codespace, Linux 6.8.0-1073-azure x86_64, 2 CPUs, 7.9 GB RAM, Docker Engine 29.9.2 |
| Host validation Python | 3.14.2, jsonschema 4.25.1. The policy suggests 4.23.0; every check passed with 4.25.1. |
| Pinned M2 image | `black-ref:0aa7ce6`, image ID `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef`, verified against [IMAGE_DIGEST.txt](../../m2-execution/docker/IMAGE_DIGEST.txt) by the pipeline (exit 72 on mismatch) |
| Revision images | [revision-data/images.csv](revision-data/images.csv): every image ID, each with base image ID equal to the M2 pin |
| testmon | `pytest-testmon==2.4.2`, hash-locked. The version is read back from each image ([testmon/](revision-data/testmon/)`<fix>/testmon-version.txt`). |
| Black source | `git clone https://github.com/psf/black.git`. Each revision is selected by its full SHA from [fix_shas.csv](stage-d-handoff/fix_shas.csv). |

## 2. Commands and exit codes

Run from the repository root.

| # | Command | Exit | Evidence |
| --- | --- | ---: | --- |
| 1 | `cd experiments/m4 && python3 -m unittest discover -s snapshot-contract-tests -v` | 0 | 19 tests, [snapshot-contract-tests.log](revision-data/logs/snapshot-contract-tests.log) |
| 2 | `cd experiments/m4 && python3 -m unittest discover -s dynamic-selection-tests -v` | 0 | 15 tests, [dynamic-selection-tests.log](revision-data/logs/dynamic-selection-tests.log) |
| 3 | `bash experiments/m4/revision-pipeline/run_revisions.sh` | 0 | [pipeline.log](revision-data/logs/pipeline.log). This step runs the recipe control, builds 10 revision images, collects 10 inventories and 5 parent snapshots, runs 10 testmon jobs, regenerates the selections and validates them. |
| 4 | `bash experiments/m4/revision-pipeline/run_head_full_suite.sh` | 0 | [full-suite/](revision-data/full-suite/)`<head>/run.json` |
| 5 | `cd experiments/m4 && python3 validate_dynamic_selection.py` | 0 | 5/5 passed, including the provenance schema |
| 6 | `bash experiments/m4/integration-demo/run_demo.sh fix-5666` | 1 (expected: 13 PASS, 1 FAIL caused by M3 input, 5 FINDING) | [integration-demo/results/fix-5666/](integration-demo/results/fix-5666/) |
| 7 | `cd experiments/m4/revision-data && sha256sum -c SHA256SUMS` | 0 | checksums of every file in `revision-data/` |

Steps 1 and 2 also run at the start of step 3. Step 3 exits 73 if either fails.

The pipeline was interrupted twice when the Codespace stopped. Both times it was resumed with the same command. Finished steps are skipped on resume, and an unfinished snapshot is collected again from scratch. The `fix-5686` parent snapshot was therefore collected twice; the second, complete collection is the one kept. `pipeline.log` shows each restart.

## 3. Results to reproduce

| Fix | Parent inventory | Head inventory | Parent snapshot ID | Parent outcomes (under coverage) | Head full suite (no coverage) | Dynamic selection | testmon at head |
| --- | ---: | ---: | --- | --- | --- | ---: | ---: |
| fix-5687 | 787 | 796 | `d5eb7d0632502a41bf62dfddc7844eb932685e4ed151c9f023760dc71eea24e5` | 784 passed, 3 skipped | 793 passed, 3 skipped | 253 | 249 |
| fix-5619 | 784 | 786 | `880f5587a118721d75ceb5eb91d86817af4e6d6b4e20ba235d3127b266641e8b` | 781 passed, 3 skipped | 783 passed, 3 skipped | 542 | 535 |
| fix-5666 | 784 | 784 | `41f2cda0b0e259487b61b08464cf6d88852ccab9a60d92fa71bbc7ae45d2b946` | 781 passed, 3 skipped | 781 passed, 3 skipped | 38 | 31 |
| fix-5683 | 782 | 783 | `3df0df03b75bde0b1daee078f883670e5c206de24c909ca4b20c375b564e09af` | 779 passed, 3 skipped | 780 passed, 3 skipped | 110 | 103 |
| fix-5686 | 781 | 782 | `0d4717fbd0ee710f8285b37243938fe6f20344ea282e28faade849b2f96b0d21` | 778 passed, 3 skipped | 779 passed, 3 skipped | 284 | 277 |

**Recipe control.** The `0aa7ce69` revision image reproduces the canonical 796-node inventory exactly.

## Getting the pinned image

The 67 MB image archive is not stored on this branch. Until M2 publishes a download link in [IMAGE_ARCHIVE.md](../../m2-execution/docker/IMAGE_ARCHIVE.md), take it from the older M4 branch, from the repository root:

```bash
git fetch origin m4-review-response
git show FETCH_HEAD:black-ref-0aa7ce6.tar.gz > black-ref-0aa7ce6.tar.gz
```

The pipeline checks its SHA-256 and image ID before using it. Don't commit the file.

## 4. Reproducing the five fix outputs

1. Load and verify the pinned image as in [IMAGE_ARCHIVE.md](../../m2-execution/docker/IMAGE_ARCHIVE.md). The pipeline loads `black-ref-0aa7ce6.tar.gz` itself if the image is absent and the file is in the repository root, and checks its SHA-256.
2. Run `pip install 'jsonschema[format]'` in the host Python.
3. Run steps 3 and 4 above. Expect about 11 minutes per fix on 2 CPUs.
4. Compare the results.
   - Selections are deterministic given the snapshots: rerunning `python3 dynamic_selection.py BLACK_CLONE --revision-data revision-data` reproduces `dynamic-selection/` byte for byte.
   - A fresh collection produces a **new** snapshot ID, because the manifest records the collection time. It should have the same inventory, outcomes and mapping counts.
   - testmon selections can vary between runs. In three runs per pair they were identical ([testmon-repeats/](testmon-repeats/README.md)).

## 4a. Independent recollection on a second host (2026-12-22)

All five parent snapshots and every parent and head inventory were collected again from the code at `3252678`, on a different host: a Windows 10 laptop (Intel i7-8550U) running Docker Engine 29.10.2 in WSL 2, with containers limited to 2 CPUs and 2 GB. The pinned image was loaded from the archive, and its image ID matched. The committed data in `revision-data/` was not replaced.

| Check, all five fixes | Result |
| --- | --- |
| Parent and head inventories | identical |
| Parent outcomes | same passed, failed and skipped counts; 0 failed |
| Mapping status, covered files and fallback set per test | identical |
| Selections regenerated from the new snapshots | `<fix>.json` and `summary.csv` byte-identical; validator 5/5 |
| Snapshot IDs | different, as expected (section 4) |
| Per-test line coverage | **not** identical: about 720 of 821,000 to 831,000 rows differ per snapshot (0.09%) |

The differing rows are only in `src/black/comments.py`, `src/black/strings.py` and `src/black/files.py`. Most are in `list_comments`, which Black caches with `lru_cache`: its body is recorded only for the test that fills the cache, not for later tests that reuse the result. What changes the cache state between collections was not investigated further.

The pipeline's last step (validation) exited 1 in this run, because `M4_REVISION_DATA` was outside the repository and provenance requires repository-relative paths. The selections were then regenerated and validated with the data inside a copy of the repository.

**Correction (`b9526fa`).** With the relative `--revision-data` path shown in section 4, `dynamic_selection.py` used to write null or wrong inventory paths into the provenance files, which then failed validation. The selected tests were not affected. It is fixed, and the command now reproduces `dynamic-selection/` byte for byte. The selector suite now has 20 tests, including four for cached functions. That rule (`CACHED_FUNCTION_CHANGED`, selector version 3) does not change any of the five selections; only the `generator` line in the provenance files differs.

## 4b. Verification of the latest code (2026-12-23)

[verify_head.sh](verify_head.sh) runs every check on a clean clone from GitHub at one exact commit and records the commands, logs and exit codes. Results: [head-verification/](head-verification/README.md).

## 4c. Image lineage

The pipeline used to record the M2 image ID in `images.csv` without checking it, also for cached images. [verify_lineage.sh](revision-pipeline/verify_lineage.sh) now checks every revision image, cached or new: its first layers must be exactly the pinned M2 image's layers, its label must name the revision, and every file committed at that revision must be in `/app` with the same content. It exits 78 otherwise.

All 10 images built on the second host pass ([image-lineage-second-host.csv](head-verification/image-lineage-second-host.csv)). These are the images used for section 4a and the testmon repeats. **The original Codespace images, which the committed snapshots come from, were not re-examined**, so their lineage still rests on `images.csv`.

## 5. What is not independently reproduced here

- The overhead measurements in [coverage-overhead-analysis.md](coverage-overhead-analysis.md) come from a different host (Apple Silicon, Colima with Rosetta) and were not rerun. The Codespace wall times above are from this host only. Don't mix the two in one table.
- There is no CI on the branch. This package is the evidence.
