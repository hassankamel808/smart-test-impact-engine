
import hashlib
import json
import tempfile
from pathlib import Path

import snapshot_store as store
import validate_snapshot as validator


COMMIT = "0aa7ce6926f097d06e348edf89937d3f770b37f1"
REPOSITORY = "psf/black"
SCOPE = "regular (no_jupyter)"


def create_snapshot(base_directory):
    """Create a small valid snapshot for store testing."""
    snapshot_dir = Path(base_directory) / "source-snapshot"
    snapshot_dir.mkdir(parents=True)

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

    manifest = {
        "schema_version": "2.0",
        "snapshot_id": "store-test-snapshot",
        "repository": REPOSITORY,
        "commit_sha": COMMIT,
        "created_at": "2026-12-06T12:00:00Z",
        "environment": {
            "operating_system": current["operating_system"],
            "python_version": current["python_version"],
            "architecture": current["architecture"],
            "docker_image": None,
            "docker_image_digest": None,
        },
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

    return snapshot_dir


def test_save_snapshot_succeeds():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        destination = store.save_snapshot(
            source,
            store_root,
        )

        assert destination.is_dir()
        assert (destination / "manifest.json").is_file()

        print("PASS: Snapshot saved successfully")


def test_retrieve_snapshot_succeeds():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        store.save_snapshot(source, store_root)

        snapshot_dir, manifest = store.get_snapshot(
            REPOSITORY,
            COMMIT,
            store_root,
            expected_scope=SCOPE,
            validation_mode="compatible",
        )

        assert snapshot_dir.is_dir()
        assert manifest["repository"] == REPOSITORY
        assert manifest["commit_sha"] == COMMIT

        print("PASS: Snapshot retrieved successfully")


def test_overwrite_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        store.save_snapshot(source, store_root)

        try:
            store.save_snapshot(source, store_root)
        except FileExistsError:
            print("PASS: Existing snapshot cannot be overwritten")
        else:
            raise AssertionError(
                "Store allowed an existing snapshot to be overwritten"
            )


def test_invalid_snapshot_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        manifest = json.loads(
            (source / "manifest.json").read_text(encoding="utf-8")
        )

        artifact = source / manifest["artifacts"]["coverage_matrix"]["path"]
        artifact.write_text("modified content", encoding="utf-8")

        try:
            store.save_snapshot(source, store_root)
        except ValueError:
            assert not store_root.exists() or not any(store_root.iterdir())
            print("PASS: Invalid snapshot rejected before storage")
        else:
            raise AssertionError(
                "Store accepted a snapshot with an invalid checksum"
            )


def test_wrong_repository_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        store.save_snapshot(source, store_root)

        try:
            store.get_snapshot(
                "another/repository",
                COMMIT,
                store_root,
                expected_scope=SCOPE,
            )
        except FileNotFoundError:
            print("PASS: Wrong repository rejected")
        else:
            raise AssertionError(
                "Store returned a snapshot for the wrong repository"
            )


def test_wrong_commit_is_rejected():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = create_snapshot(base)
        store_root = base / "store"

        store.save_snapshot(source, store_root)

        wrong_commit = "1" * 40

        try:
            store.get_snapshot(
                REPOSITORY,
                wrong_commit,
                store_root,
                expected_scope=SCOPE,
            )
        except FileNotFoundError:
            print("PASS: Wrong commit rejected")
        else:
            raise AssertionError(
                "Store returned a snapshot for the wrong commit"
            )
