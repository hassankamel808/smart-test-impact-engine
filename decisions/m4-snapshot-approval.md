# M4 coverage snapshot approval record

**Status: awaiting the project leader.** M4 prepared this record. It takes effect only when the project leader approves it in a pull-request review, and M4 must not edit it afterwards. A strict validation profile may list only snapshot IDs approved here.

## Canonical snapshot

| Item | Value |
| --- | --- |
| Repository | `psf/black` |
| Commit | `0aa7ce6926f097d06e348edf89937d3f770b37f1` |
| Docker image ID | `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` (`m2-execution/docker/IMAGE_DIGEST.txt`) |
| Production source scope | all first-party Python under `src/` (`src/black`, `src/blackd`, `src/blib2to3`) and `action/main.py` |
| Test inventory | 796 node IDs, `experiments/m4/canonical-coverage-snapshot/collected-test-ids.txt`, equal to M2's `inventory/expected_tests.txt` |
| Snapshot ID | `da716257b3dd40bacf7e25de4420c63bbd93634d7e062c3c75418c0589c99bef` |
| Manifest | `experiments/m4/canonical-coverage-snapshot/manifest.json` |
| Intended use | Coverage footprints for selections at `0aa7ce69`, and the qualified pilot for historical fixes. Not parent-revision evidence for any other commit. |

## Validation states

| State | Meaning | Canonical snapshot |
| --- | --- | --- |
| Structural | Schema, artifact sizes and SHA-256 | passes |
| Compatible | Matches the environment profile | passes |
| Technically validated by M4 | M4 checked inventory reconciliation, M2 outcomes and scope | yes |
| **Approved for project use** | Listed in this record and approved by the leader | **pending** |

## Revision snapshots

These snapshots were collected on 2026-12-19 by `experiments/m4/revision-pipeline/run_revisions.sh`, on a GitHub Codespace (Linux x86_64, 2 CPUs, Docker 29.9.2). Each revision image is built `FROM` the pinned M2 image `sha256:97ad1d4c…274ef`. Only `/app` is replaced with the revision's source; see `experiments/m4/revision-data/images.csv`.

| Fix | Parent commit | Revision image ID | Snapshot ID | Tests | Outcomes | Mapped / fallback | Intended use |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| fix-5687 | `8f4a058eeb2c664ef1cc2847d3882fc4a82fe3fa` | `sha256:fa7682bcb3fce3c59af9caa0938305bb9eb09ff73aed72fc344f52854bb055d2` | `d5eb7d0632502a41bf62dfddc7844eb932685e4ed151c9f023760dc71eea24e5` | 787 | 784 passed, 3 skipped | 780 / 7 | parent-revision selection for fix-5687 only |
| fix-5619 | `ca3def85254274624c2e3909c9e36f832bb0cd05` | `sha256:3ffacf2c313245d642588d4c63080c1cdd4826fb25dcb7c25c3d6d075ba87397` | `880f5587a118721d75ceb5eb91d86817af4e6d6b4e20ba235d3127b266641e8b` | 784 | 781 passed, 3 skipped | 777 / 7 | parent-revision selection for fix-5619 only |
| fix-5666 | `a2673740565ec4c29a265c74ea93a2e6da2db79b` | `sha256:3bbd852cfbea363c050d1a6452427fa72a1277abc5b179c65679d4b1e52dc5fb` | `41f2cda0b0e259487b61b08464cf6d88852ccab9a60d92fa71bbc7ae45d2b946` | 784 | 781 passed, 3 skipped | 777 / 7 | parent-revision selection for fix-5666 only |
| fix-5683 | `4724f13b7c6e246fc015d809f14b3de605819496` | `sha256:e97d92bcd5eaa012c3bbd608bb7c8a620cfc4887ac1c6cdd66a4311417b881e7` | `3df0df03b75bde0b1daee078f883670e5c206de24c909ca4b20c375b564e09af` | 782 | 779 passed, 3 skipped | 775 / 7 | parent-revision selection for fix-5683 only |
| fix-5686 | `57482969ff77a50188f7e29030bf5da37bcb6c5a` | `sha256:4c83d164fda51e3d662342f3a63e376a38691f5ad09b649cb5518f893632a1c8` | `0d4717fbd0ee710f8285b37243938fe6f20344ea282e28faade849b2f96b0d21` | 781 | 778 passed, 3 skipped | 774 / 7 | parent-revision selection for fix-5686 only |

Each parent has 7 mandatory-fallback tests. These are the canonical 8 minus `tests/test_black.py::test_docstring_with_custom_doctest_option`, which `fix-5687` added and so doesn't exist at any parent.

State: structurally valid and technically validated by M4 (the executed IDs equal each revision's collect-only inventory; outcomes recorded). **Not yet approved.**

**Decision needed from the leader: strict mode for revision images.** Strict mode currently requires the snapshot's image digest to equal the M2 pin. A revision snapshot records its own revision image ID instead, whose base is the M2 pin. There are two ways to approve these snapshots:

- **(a)** Extend the strict check to accept an image whose base image ID equals the M2 pin, read from `images.csv`.
- **(b)** Approve them as "compatible and listed" rather than strict.

M4 recommends (a). M4 will not change the strict check until the leader chooses.

Approved by (project leader): ____  Date: ____
