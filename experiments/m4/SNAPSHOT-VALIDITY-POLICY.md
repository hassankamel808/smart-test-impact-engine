# Coverage snapshot validity policy

The v2 contract is defined by [coverage-snapshot-schema.json](coverage-snapshot-schema.json). The validator applies Draft 2020-12 with RFC 3339 format checking, and then verifies the filesystem and caller's expectations. It rejects unsupported versions. Preserve earlier submissions under their original contract. Import historical data only when the original evidence supports every required v2 field, or recollect it as a new snapshot.

| Mode | Required evidence |
| --- | --- |
| Structural | A v2 manifest with canonical lowercase repository and commit syntax, valid timestamp, tool and configuration metadata, and all six declared artifacts. Each artifact must be a distinct regular file within the snapshot, without symlinks, and match its declared positive byte length and SHA-256. Optional expected repository and commit are checked when supplied. |
| Compatible | All structural checks plus exact agreement with a caller-supplied external profile. The profile pins the repository, commit, entire environment and configuration objects, dependency freeze checksum and coverage configuration checksum. A difference rejects the snapshot. |
| Strict or canonical | All compatible checks, with the exact Docker image digest pinned in M2’s checked-in digest file and an external approval record listing this exact snapshot ID. The approval authority must verify the image against the M2 pin and review scope, inventory reconciliation and collection provenance before listing an ID. |

The expected profile is trusted input from the experiment owner or consumer. Keep it outside the snapshot and publish it through the project’s approval channel. Its keys are `repository`, `commit_sha`, `environment`, `configuration`, and `artifact_sha256` with `dependency_lock` and `coverage_config` digests. A canonical profile also includes the `approved_snapshot_ids` list. An archived image identifier, a code revision, or a profile copied from a candidate supplies no approval by itself. The [canonical environment manifest](canonical-environment-manifest.json) records the observed M2 pin, the independently checked lock and coverage configuration, the leader-confirmed scope, and M4 technical approval for the collected snapshot.

A snapshot ID is SHA-256 of the sorted-key, compact UTF-8 JSON manifest. The store key is `owner/repository/commit/snapshot_id`. Saving validates the source and the staged copy before publishing atomically. Duplicate IDs fail, while a new run or configuration has its own ID. The store copies the integrity-checked files declared in the manifest. Collection logs, timing and pytest phase records remain in the run directory. Access to the store and approval profile must be controlled by the experiment owner. Hashes detect content changes and the external list binds the approved manifest.

A change in SHA, runtime, dependencies, configuration, collection command, worker count, or source and test scopes requires a new compatible snapshot. Treat an incompatible or missing snapshot as unavailable and use the full-suite fallback when producing experimental selector results. A consumer can still inspect historical evidence using structural validation.

```bash
python -m pip install 'jsonschema[format]==4.23.0'
python -m unittest discover -s snapshot-contract-tests -v
python validate_snapshot.py snapshot-contract-tests/fixtures/valid
python validate_snapshot.py SNAPSHOT --mode strict --expected-profile APPROVED_PROFILE.json
python snapshot_store.py save SNAPSHOT STORE
python snapshot_store.py get OWNER/REPOSITORY COMMIT STORE SNAPSHOT_ID --mode strict --expected-profile APPROVED_PROFILE.json
```

Run these commands from `experiments/m4` using Python 3.9 or newer. The valid and invalid samples in `snapshot-contract-tests/fixtures` are synthetic contract fixtures. M4 applied these rules to the canonical snapshot and verified strict validation and retrieval. Leader ratification of the policy remains pending.
