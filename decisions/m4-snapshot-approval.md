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

Parent-revision snapshots from `experiments/m4/revision-pipeline/` will be added here, one row each (commit, image ID, snapshot ID), after they are collected.

Approved by (project leader): ____  Date: ____
