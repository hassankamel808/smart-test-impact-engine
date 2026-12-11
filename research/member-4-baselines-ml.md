# Member 4 — Baselines and ML

This submission covers the M4 work independent of M5. The requester excluded the historical three-selector benchmark, shared fault-label reconciliation, and Windows 619/74 reconciliation.

| Task | Status | Evidence and dependency |
| --- | --- | --- |
| v2 schema and validation modes | Completed | [Schema](../experiments/m4/coverage-snapshot-schema.json), [validator](../experiments/m4/validate_snapshot.py), and [contract tests](../experiments/m4/snapshot-contract-tests/test_contract.py). |
| Immutable store and validity rules | Completed for M4 | [Store](../experiments/m4/snapshot_store.py) and [validity policy](../experiments/m4/SNAPSHOT-VALIDITY-POLICY.md). Project leader ratification of the policy and M3 integration are separate project actions. |
| M2 environment and scope | Completed | Independently verified M2’s exact archived image, checked all 48 pinned packages against the actual freeze, and recorded the leader-confirmed first-party scope. [Environment profile](../experiments/m4/canonical-environment-manifest.json), [scope](../experiments/m4/production-source-scope.md). |
| Canonical coverage snapshot | Completed | 796 collected IDs, 793 passes, and three skips. Manifest, artifact checksums, strict validation, store insertion, and strict retrieval verified. [Canonical manifest](../experiments/m4/canonical-coverage-snapshot/manifest.json). |
| Canonical mapping and fallback audit | Completed | 788 mapped nodes across 32 files and eight mandatory fallbacks. The `mode.py` scenario selects 533 direct hits and 541 after fallback. [Mapping audit](../experiments/m4/coverage-mapping-audit.md), [exact IDs](../experiments/m4/canonical-mode-selected-tests.csv). |
| Windows 619/74 outputs | Excluded | The requester excluded Windows reconciliation from this submission. The historical prototype and reported figures remain available. [Windows status](../experiments/m4/coverage-mapping-audit.md). |
| Repeated overhead | Completed | Three serial measurements in the exact M2 image. Median full suite 63.13 s, warm selection 59.44 s, and first use 385.69 s. [Overhead analysis](../experiments/m4/coverage-overhead-analysis.md). |
| Historical selector comparison | Deferred | M5-dependent revision approval and labels are out of scope for this submission. [Retained diagnostics](../experiments/m4/baseline-comparison.csv), [testmon notes](../experiments/m4/testmon-benchmark.md). |
| Shared M5 data inventory | Deferred | The retained 796-node M2/M4 evidence join is available. [Shared inventory](../experiments/m4/shared-data-inventory.csv). |
| Competitor evidence and ML decision | Completed | [Evidence summary](../experiments/m4/competitor-evidence-summary.md), [no-go decision](../experiments/m4/ml-go-no-go.md). |

## Reproduction

From `experiments/m4`:

1. Install `jsonschema[format]==4.23.0` in the host validation environment and run `python -m unittest discover -s snapshot-contract-tests -v`.
2. Load and verify the exact image per the [M2 archive instructions](../m2-execution/docker/IMAGE_ARCHIVE.md). Run `bash run_snapshot.sh NEW_OUTPUT_DIRECTORY`. The collector verifies both pytest inventories against the 796-node reference, records the actual commands in the manifest, and exports data from a SQLite database written on container-local storage.
3. Verify the delivered snapshot with `python validate_snapshot.py canonical-coverage-snapshot --mode strict --expected-profile canonical-environment-manifest.json`. Strict validation of a new capture requires reviewing its provenance and adding its new ID to a caller-trusted approval profile.
4. Run `python audit_canonical_snapshot.py` to regenerate the canonical audit and exact diagnostic IDs. The archived Docker diagnostic exports remain reproducible with `python audit_docker_exports.py`.
5. Run `python measure_overhead.py NEW_DIRECTORY --repeats 3` from the same Docker-enabled environment for timing. Keep the directory on a filesystem mounted into Docker.

The canonical run and timing replicates used Docker Engine 29.2.1 in a local Colima VM on Apple Silicon, running the exact AMD64 M2 image with emulation. The measured wall times apply to this host.
