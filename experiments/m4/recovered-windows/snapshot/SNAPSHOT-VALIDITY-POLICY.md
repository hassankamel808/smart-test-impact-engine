
# Coverage Snapshot Validity and Invalidation Policy

## 1. Purpose

This policy defines when a stored coverage snapshot can be validated, retrieved, and safely used by the Smart Test Impact Engine.

## 2. Validation Modes

The validator supports three modes.

### 2.1 Structural Validation

Checks:
- Manifest exists and contains valid JSON.
- Manifest conforms to the declared JSON Schema.
- Repository and commit identity match when requested.
- Snapshot validity status is `valid`.
- All four required artifacts exist and are non-empty.
- Artifact paths remain inside the snapshot directory.
- SHA-256 checksums match.

Environment mismatches do not cause structural validation to fail.

### 2.2 Compatible Validation

Performs all structural checks and additionally compares:
- Python version.
- Operating system and architecture.
- pytest version.
- Coverage.py version.
- pytest-cov version.
- Requested test scope.

Compatibility differences are reported as warnings. They do not automatically prove that a snapshot is unusable.

### 2.3 Strict Canonical Validation

Performs structural and compatibility checks.

Additionally:
- Requires an expected commit SHA.
- Requires an expected test scope.
- Requires recorded Docker image information.
- Requires a valid Docker image SHA-256 digest.
- Rejects environment or test-scope mismatches.

Strict validation is intended for approving canonical benchmark snapshots collected in the agreed Docker environment.

## 3. Required Artifacts

Every version 2.0 snapshot must contain:

1. Raw Coverage.py data.
2. Coverage matrix.
3. Per-test coverage mapping.
4. Collected test inventory.

Every artifact must have:
- A relative path inside the snapshot directory.
- A non-empty file.
- A recorded SHA-256 checksum.

## 4. Invalidation Rules

A snapshot must be rejected when:
- Its manifest is missing or invalid.
- Its schema version or structure is unsupported.
- Its repository or commit SHA does not match the requested identity.
- Its validity status is stale or invalid.
- A required artifact is missing or empty.
- An artifact checksum does not match.
- An artifact path escapes the snapshot directory.

## 5. Compatibility Rules

Environment differences must be reported.

A difference does not automatically mean that the snapshot is unusable for historical or structural analysis.

Strict canonical validation rejects compatibility mismatches.

## 6. Staleness

A snapshot belongs to the exact commit recorded in its manifest.

A newer repository HEAD does not automatically invalidate an older snapshot. However, that snapshot must not be used as coverage data for a different commit.

Snapshots may be manually marked stale when their data is known to be outdated or unreliable.

## 7. Invalidation Metadata

When invalidating a snapshot:
- Set `validity.status` to `stale` or `invalid`.
- Record the reason in `validity.invalid_reason`.
- Preserve the original coverage artifacts for traceability.

## 8. Schema Versioning

Version 2.0 introduces structured artifact paths and SHA-256 checksums.

Older version 1.0 snapshots are historical records and must not be silently treated as version 2.0 snapshots.

A migration must explicitly verify and generate any missing metadata. Unknown schema versions must be rejected.

## 9. Validation Outcomes

- **Valid:** All checks required by the selected validation mode pass.
- **Warning:** Structural checks pass, but compatibility differences require review.
- **Rejected:** A required check fails.
