
import argparse
import hashlib
import json
import platform
import re
import sys

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


REQUIRED_ARTIFACTS = [
    "raw_coverage",
    "coverage_matrix",
    "per_test_mapping",
    "test_inventory",
]


def get_current_environment():
    """Collect the current Python, platform, and tool versions."""
    result = {
        "python_version": platform.python_version(),
        "architecture": platform.machine(),
        "operating_system": platform.platform(),
    }

    packages = {
        "pytest_version": "pytest",
        "coverage_version": "coverage",
        "pytest_cov_version": "pytest-cov",
    }

    for field, package in packages.items():
        try:
            result[field] = version(package)
        except PackageNotFoundError:
            result[field] = None

    return result


def calculate_sha256(file_path):
    """Calculate a file's SHA-256 checksum."""
    digest = hashlib.sha256()

    with Path(file_path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def add_error(errors, message):
    errors.append(message)


def add_warning(warnings, message):
    warnings.append(message)


def validate_artifacts(snapshot_dir, manifest, errors):
    """Check artifact paths, existence, size, and checksums."""
    artifacts = manifest.get("artifacts", {})

    for artifact_name in REQUIRED_ARTIFACTS:
        artifact = artifacts.get(artifact_name)

        if not isinstance(artifact, dict):
            add_error(
                errors,
                f"Missing or invalid artifact definition: {artifact_name}",
            )
            continue

        relative_path = artifact.get("path")
        expected_hash = artifact.get("sha256")

        if not isinstance(relative_path, str) or not relative_path:
            add_error(
                errors,
                f"Invalid artifact path: {artifact_name}",
            )
            continue

        if not isinstance(expected_hash, str) or not re.fullmatch(
            r"[a-fA-F0-9]{64}", expected_hash
        ):
            add_error(
                errors,
                f"Invalid SHA-256 checksum: {artifact_name}",
            )
            continue

        artifact_relative = Path(relative_path)

        if artifact_relative.is_absolute():
            add_error(
                errors,
                f"Absolute artifact path is not allowed: {relative_path}",
            )
            continue

        artifact_path = (snapshot_dir / artifact_relative).resolve()

        if not artifact_path.is_relative_to(snapshot_dir):
            add_error(
                errors,
                f"Artifact path escapes snapshot directory: {relative_path}",
            )
            continue

        if not artifact_path.is_file():
            add_error(
                errors,
                f"Artifact file is missing: {relative_path}",
            )
            continue

        if artifact_path.stat().st_size == 0:
            add_error(
                errors,
                f"Artifact file is empty: {relative_path}",
            )
            continue

        actual_hash = calculate_sha256(artifact_path)

        if actual_hash.lower() != expected_hash.lower():
            add_error(
                errors,
                f"SHA-256 checksum mismatch: {artifact_name}",
            )


def validate_snapshot(
    snapshot_dir,
    schema_path,
    mode="structural",
    expected_commit=None,
    expected_scope=None,
    expected_repository=None,
):
    """
    Validate a coverage snapshot.

    Modes:
      structural: schema, identity, artifacts, and checksums.
      compatible: structural checks plus compatibility warnings.
      strict: all checks, with incompatibilities rejected.
    """
    snapshot_dir = Path(snapshot_dir).resolve()
    schema_path = Path(schema_path).resolve()

    errors = []
    warnings = []

    if mode not in ("structural", "compatible", "strict"):
        return False, ["Unknown validation mode."], warnings

    manifest_path = snapshot_dir / "manifest.json"

    if not manifest_path.is_file():
        return False, ["Manifest file is missing."], warnings

    if not schema_path.is_file():
        return False, ["Schema file is missing."], warnings

    try:
        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8-sig")
        )
        schema = json.loads(
            schema_path.read_text(encoding="utf-8-sig")
        )
    except (json.JSONDecodeError, OSError) as exc:
        return False, [f"Could not read JSON: {exc}"], warnings

    if not isinstance(manifest, dict):
        return False, ["Manifest must contain a JSON object."], warnings

    # 1. Check that the schema itself is valid.
    try:
        Draft202012Validator.check_schema(schema)
    except Exception as exc:
        return False, [f"Invalid JSON Schema: {exc}"], warnings

    # 2. Validate the manifest against the schema.
    validator = Draft202012Validator(
        schema,
        format_checker=FormatChecker(),
    )

    for error in validator.iter_errors(manifest):
        location = ".".join(
            str(part) for part in error.absolute_path
        ) or "root"

        add_error(
            errors,
            f"Schema error at '{location}': {error.message}",
        )

    # 3. Check repository identity.
    repository = manifest.get("repository")

    if expected_repository and repository != expected_repository:
        add_error(
            errors,
            f"Repository mismatch: expected {expected_repository}, "
            f"found {repository}",
        )

    # 4. Check commit identity.
    actual_commit = manifest.get("commit_sha", "")

    if expected_commit:
        if not isinstance(actual_commit, str) or (
            actual_commit.lower() != expected_commit.lower()
        ):
            add_error(
                errors,
                f"Commit mismatch: expected {expected_commit}, "
                f"found {actual_commit}",
            )

    # 5. Check snapshot validity status.
    validity = manifest.get("validity", {})
    status = validity.get("status") if isinstance(validity, dict) else None

    if status != "valid":
        reason = (
            validity.get("invalid_reason")
            if isinstance(validity, dict)
            else None
        )
        add_error(
            errors,
            f"Snapshot is not usable. Status: {status}. Reason: {reason}",
        )

    # 6. Check artifacts and checksums.
    validate_artifacts(snapshot_dir, manifest, errors)

    # 7. Structural mode stops compatibility checking here.
    if mode == "structural":
        return len(errors) == 0, errors, warnings

    # 8. Compare recorded environment with current environment.
    current = get_current_environment()
    recorded_environment = manifest.get("environment", {})
    recorded_tools = manifest.get("tools", {})

    environment_checks = {
        "python_version": (
            recorded_environment.get("python_version"),
            current.get("python_version"),
        ),
        "architecture": (
            recorded_environment.get("architecture"),
            current.get("architecture"),
        ),
        "operating_system": (
            recorded_environment.get("operating_system"),
            current.get("operating_system"),
        ),
        "pytest_version": (
            recorded_tools.get("pytest_version"),
            current.get("pytest_version"),
        ),
        "coverage_version": (
            recorded_tools.get("coverage_version"),
            current.get("coverage_version"),
        ),
        "pytest_cov_version": (
            recorded_tools.get("pytest_cov_version"),
            current.get("pytest_cov_version"),
        ),
    }

    for name, (recorded, actual) in environment_checks.items():
        if recorded != actual:
            add_warning(
                warnings,
                f"Environment mismatch for {name}: "
                f"snapshot={recorded}, current={actual}",
            )

    # 9. Check test scope.
    test_configuration = manifest.get("test_configuration", {})
    recorded_scope = test_configuration.get("scope")

    if expected_scope and recorded_scope != expected_scope:
        add_warning(
            warnings,
            f"Test scope mismatch: expected {expected_scope}, "
            f"snapshot has {recorded_scope}",
        )

    # 10. Strict mode requires canonical Docker provenance.
    if mode == "strict":
        docker_image = recorded_environment.get("docker_image")
        docker_digest = recorded_environment.get("docker_image_digest")

        if not docker_image:
            add_error(
                errors,
                "Strict validation requires a recorded Docker image.",
            )

        if not isinstance(docker_digest, str) or not re.fullmatch(
            r"sha256:[a-fA-F0-9]{64}", docker_digest
        ):
            add_error(
                errors,
                "Strict validation requires a valid Docker image digest.",
            )

        if not expected_commit:
            add_error(
                errors,
                "Strict validation requires an expected commit SHA.",
            )

        if not expected_scope:
            add_error(
                errors,
                "Strict validation requires an expected test scope.",
            )

        if warnings:
            for warning in warnings:
                add_error(
                    errors,
                    f"Strict compatibility failure: {warning}",
                )

    return len(errors) == 0, errors, warnings


def main():
    parser = argparse.ArgumentParser(
        description="Coverage Snapshot Validator"
    )

    parser.add_argument("snapshot_directory")
    parser.add_argument("schema_path")

    parser.add_argument(
        "--mode",
        choices=["structural", "compatible", "strict"],
        default="structural",
    )

    parser.add_argument("--expected-commit")
    parser.add_argument("--expected-scope")
    parser.add_argument("--expected-repository")

    args = parser.parse_args()

    try:
        success, errors, warnings = validate_snapshot(
            args.snapshot_directory,
            args.schema_path,
            mode=args.mode,
            expected_commit=args.expected_commit,
            expected_scope=args.expected_scope,
            expected_repository=args.expected_repository,
        )
    except Exception as exc:
        print(f"SNAPSHOT VALIDATION FAILED\n- {exc}")
        sys.exit(1)

    print(f"Validation mode: {args.mode}")

    if success:
        print("SNAPSHOT VALIDATION PASSED")
    else:
        print("SNAPSHOT VALIDATION FAILED")

    for error in errors:
        print(f"- ERROR: {error}")

    for warning in warnings:
        print(f"- WARNING: {warning}")

    if success and warnings:
        print("Result: passed with compatibility warnings.")
    elif success:
        print("Result: all requested checks passed.")

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
