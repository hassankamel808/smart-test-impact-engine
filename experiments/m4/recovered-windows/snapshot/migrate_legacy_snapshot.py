
import hashlib
import json
import platform
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COMMIT = "0aa7ce6926f097d06e348edf89937d3f770b37f1"

SOURCE = ROOT / "coverage-snapshots" / "black" / COMMIT

DESTINATION = (
    ROOT / "coverage-snapshots" / "psf" / "black"
    / COMMIT / "regular-no_jupyter"
)

STAGING = DESTINATION.with_name(
    DESTINATION.name + ".migration-temp"
)

ARTIFACTS = {
    "raw_coverage": ".coverage-regular",
    "coverage_matrix": "coverage-matrix.csv",
    "per_test_mapping": "per-test-line-coverage.csv",
    "test_inventory": "collected-test-ids.txt",
}


def calculate_sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def main():
    if not SOURCE.is_dir():
        raise FileNotFoundError(
            f"Original snapshot not found: {SOURCE}"
        )

    if DESTINATION.exists() or STAGING.exists():
        raise FileExistsError(
            "Destination or temporary folder already exists. "
            "Nothing was overwritten."
        )

    original_manifest = json.loads(
        (SOURCE / "manifest.json").read_text(
            encoding="utf-8-sig"
        )
    )

    if original_manifest["schema_version"] != "1.0":
        raise ValueError("Expected an original v1.0 manifest.")

    if original_manifest["commit_sha"] != COMMIT:
        raise ValueError("Commit SHA does not match.")

    if original_manifest["validity"]["status"] != "valid":
        raise ValueError("Original snapshot is not marked valid.")

    STAGING.mkdir(parents=True)

    try:
        migrated_artifacts = {}

        for name, filename in ARTIFACTS.items():
            source_file = SOURCE / filename

            if not source_file.is_file():
                raise FileNotFoundError(
                    f"Missing artifact: {source_file}"
                )

            copied_file = STAGING / filename
            shutil.copy2(source_file, copied_file)

            migrated_artifacts[name] = {
                "path": filename,
                "sha256": calculate_sha256(copied_file),
            }

            print(f"Copied and hashed: {filename}")

        manifest = {
            "schema_version": "2.0",
            "snapshot_id": (
                original_manifest["snapshot_id"] + "-v2-migrated"
            ),
            "repository": original_manifest["repository"],
            "commit_sha": original_manifest["commit_sha"],
            "created_at": original_manifest["created_at"],
            "environment": {
                "operating_system": (
                    original_manifest["environment"]["operating_system"]
                ),
                "python_version": (
                    original_manifest["environment"]["python_version"]
                ),
                "architecture": platform.machine(),
                "docker_image": None,
                "docker_image_digest": None,
            },
            "tools": original_manifest["tools"],
            "test_configuration": {
                "scope": (
                    original_manifest["test_configuration"]["scope"]
                ),
                "collection_command": (
                    original_manifest["test_configuration"]
                    ["collection_command"]
                ),
                "coverage_command": (
                    original_manifest["test_configuration"]
                    ["coverage_command"]
                ),
                "test_count": (
                    original_manifest["test_configuration"]["test_count"]
                ),
                "coverage_scope": (
                    "pytest-cov default source discovery; "
                    "no explicit --cov target recorded"
                ),
                "worker_count": 8,
            },
            "artifacts": migrated_artifacts,
            "validity": {
                "status": "valid",
                "invalid_reason": None,
            },
        }

        (STAGING / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )

        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        STAGING.rename(DESTINATION)

        print("\nMIGRATION COPY CREATED")
        print("Original snapshot preserved:", SOURCE)
        print("New snapshot:", DESTINATION)
        print("Artifacts copied:", len(migrated_artifacts))
        print("Next: validate the new snapshot.")

    except Exception:
        shutil.rmtree(STAGING, ignore_errors=True)
        raise


if __name__ == "__main__":
    main()
