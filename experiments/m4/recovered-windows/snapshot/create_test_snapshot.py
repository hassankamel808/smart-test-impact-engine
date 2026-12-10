
import hashlib
import json
import platform
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / "snapshot-test-source"
ARTIFACTS = SNAPSHOT / "artifacts"

ARTIFACTS.mkdir(parents=True, exist_ok=True)

files = {
    "raw_coverage": ("coverage.data", b"TEST COVERAGE DATA\n"),
    "coverage_matrix": ("coverage-matrix.csv", b"test_id,source_file\n"),
    "per_test_mapping": ("per-test-mapping.csv", b"test_id,line\n"),
    "test_inventory": ("test-inventory.txt", b"tests/test_example.py::test_one\n"),
}

artifact_manifest = {}

for key, (filename, content) in files.items():
    path = ARTIFACTS / filename
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()

    artifact_manifest[key] = {
        "path": f"artifacts/{filename}",
        "sha256": digest
    }

manifest = {
    "schema_version": "2.0",
    "snapshot_id": "black-test-snapshot",
    "repository": "psf/black",
    "commit_sha": "0aa7ce6926f097d06e348edf89937d3f770b37f1",
    "created_at": datetime.now(timezone.utc).isoformat(),
    "environment": {
        "operating_system": platform.platform(),
        "python_version": platform.python_version(),
        "architecture": platform.machine(),
        "docker_image": None,
        "docker_image_digest": None
    },
    "tools": {
        "pytest_version": "9.2.0",
        "coverage_version": "7.17.3",
        "pytest_cov_version": "7.1.0"
    },
    "test_configuration": {
        "scope": "regular (no_jupyter)",
        "collection_command": "python -m pytest tests --collect-only",
        "coverage_command": "python -m pytest tests --cov",
        "test_count": 1,
        "coverage_scope": "src/black",
        "worker_count": 1
    },
    "artifacts": artifact_manifest,
    "validity": {
        "status": "valid",
        "invalid_reason": None
    }
}

manifest_path = SNAPSHOT / "manifest.json"
manifest_path.write_text(
    json.dumps(manifest, indent=2),
    encoding="utf-8"
)

print("TEST SNAPSHOT CREATED")
print("Location:", SNAPSHOT)
print("Artifacts:", len(files))
print("Manifest:", manifest_path)
