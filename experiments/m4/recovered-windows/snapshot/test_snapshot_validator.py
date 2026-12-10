
import hashlib
import json

import validate_snapshot as validator


COMMIT = "0aa7ce6926f097d06e348edf89937d3f770b37f1"
REPOSITORY = "psf/black"
SCOPE = "regular (no_jupyter)"


def create_snapshot(tmp_path, docker=False):
    """Create a small, valid snapshot for testing."""
    snapshot_dir = tmp_path / "snapshot"
    snapshot_dir.mkdir()

    artifact_names = [
        "raw_coverage",
        "coverage_matrix",
        "per_test_mapping",
        "test_inventory",
    ]

    artifacts = {}

    for name in artifact_names:
        filename = f"{name}.txt"
        content = f"test artifact: {name}".encode("utf-8")
        (snapshot_dir / filename).write_bytes(content)

        artifacts[name] = {
            "path": filename,
            "sha256": hashlib.sha256(content).hexdigest(),
        }

    current = validator.get_current_environment()

    # Keep environment properties separate from tool versions.
    environment = {
        "operating_system": current["operating_system"],
        "python_version": current["python_version"],
        "architecture": current["architecture"],
        "docker_image": (
            "example/black:baseline" if docker else None
        ),
        "docker_image_digest": (
            "sha256:" + "a" * 64 if docker else None
        ),
    }

    manifest = {
        "schema_version": "2.0",
        "snapshot_id": "validator-test-snapshot",
        "repository": REPOSITORY,
        "commit_sha": COMMIT,
        "created_at": "2026-12-06T12:00:00Z",
        "environment": environment,
        "tools": {
            "pytest_version": current["pytest_version"],
            "coverage_version": current["coverage_version"],
            "pytest_cov_version": current["pytest_cov_version"],
        },
        "test_configuration": {
            "scope": SCOPE,
            "collection_command": "pytest --collect-only",
            "coverage_command": "pytest --cov",
            "test_count": 10,
            "coverage_scope": "src/black",
            "worker_count": 1,
        },
        "artifacts": artifacts,
        "validity": {
            "status": "valid",
            "invalid_reason": None,
        },
    }

    (snapshot_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    return snapshot_dir, manifest


def run_validation(snapshot_dir, mode="structural", **kwargs):
    return validator.validate_snapshot(
        snapshot_dir,
        "coverage-snapshot-schema.json",
        mode=mode,
        **kwargs,
    )


def test_structural_validation_passes(tmp_path):
    snapshot_dir, _ = create_snapshot(tmp_path)

    success, errors, warnings = run_validation(snapshot_dir)

    assert success, errors
    assert errors == []
    assert warnings == []


def test_checksum_mismatch_is_rejected(tmp_path):
    snapshot_dir, manifest = create_snapshot(tmp_path)

    artifact_path = (
        snapshot_dir / manifest["artifacts"]["coverage_matrix"]["path"]
    )
    artifact_path.write_text("modified content", encoding="utf-8")

    success, errors, _ = run_validation(snapshot_dir)

    assert not success
    assert any(
        "checksum mismatch" in error.lower()
        for error in errors
    )


def test_compatible_mode_reports_environment_warning(tmp_path):
    snapshot_dir, manifest = create_snapshot(tmp_path)

    manifest["environment"]["python_version"] = "0.0.0"

    (snapshot_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    success, errors, warnings = run_validation(
        snapshot_dir,
        mode="compatible",
    )

    assert success, errors
    assert errors == []
    assert any(
        "python_version" in warning
        for warning in warnings
    )


def test_strict_mode_rejects_missing_docker_provenance(tmp_path):
    snapshot_dir, _ = create_snapshot(tmp_path)

    success, errors, _ = run_validation(
        snapshot_dir,
        mode="strict",
        expected_commit=COMMIT,
        expected_scope=SCOPE,
        expected_repository=REPOSITORY,
    )

    assert not success
    assert any("Docker image" in error for error in errors)
    assert any("Docker image digest" in error for error in errors)


def test_strict_mode_rejects_environment_mismatch(tmp_path):
    snapshot_dir, manifest = create_snapshot(
        tmp_path,
        docker=True,
    )

    manifest["environment"]["python_version"] = "0.0.0"

    (snapshot_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    success, errors, _ = run_validation(
        snapshot_dir,
        mode="strict",
        expected_commit=COMMIT,
        expected_scope=SCOPE,
        expected_repository=REPOSITORY,
    )

    assert not success
    assert any(
        "python_version" in error
        for error in errors
    )


def test_strict_mode_passes_with_complete_provenance(tmp_path):
    snapshot_dir, _ = create_snapshot(
        tmp_path,
        docker=True,
    )

    success, errors, warnings = run_validation(
        snapshot_dir,
        mode="strict",
        expected_commit=COMMIT,
        expected_scope=SCOPE,
        expected_repository=REPOSITORY,
    )

    assert success, errors
    assert errors == []
    assert warnings == []
