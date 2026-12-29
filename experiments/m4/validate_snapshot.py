"""Validate a v2 snapshot against the schema and a caller-trusted profile."""

import argparse
import hashlib
import json
import stat
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_PATH = Path(__file__).with_name("coverage-snapshot-schema.json")
M2_IMAGE_PIN = SCHEMA_PATH.parents[2] / "m2-execution/docker/IMAGE_DIGEST.txt"
MODES = ("structural", "compatible", "strict", "canonical")
PROFILE_FIELDS = ("repository", "commit_sha", "environment", "configuration")
PROFILE_ARTIFACTS = ("dependency_lock", "coverage_config")


def read_json(path):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON property: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=unique_object, parse_constant=invalid_constant)


def calculate_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_id(manifest):
    content = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def artifact_path(root, relative):
    path = root
    for part in relative.split("/"):
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Symbolic link in snapshot path: {relative}")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"Path escapes snapshot: {relative}")
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError(f"Expected regular file: {relative}")
    return path


def compatibility_profile(manifest):
    return {
        **{field: deepcopy(manifest[field]) for field in PROFILE_FIELDS},
        "artifact_sha256": {
            name: manifest["artifacts"][name]["sha256"] for name in PROFILE_ARTIFACTS
        },
    }


def validate_snapshot(snapshot_dir, schema_path=SCHEMA_PATH, *, mode="structural",
                      expected_repository=None, expected_commit=None, expected_profile=None):
    """Return the validated manifest or raise ValueError/OSError."""
    if mode not in MODES:
        raise ValueError(f"Unknown validation mode: {mode}")
    root = Path(snapshot_dir).resolve()
    manifest = read_json(artifact_path(root, "manifest.json"))
    if not isinstance(manifest, dict):
        raise ValueError("Manifest must be a JSON object")
    if manifest.get("schema_version") != 2:
        raise ValueError(f"Unsupported snapshot schema version: {manifest.get('schema_version')}")
    schema = read_json(SCHEMA_PATH)
    if Path(schema_path).resolve() != SCHEMA_PATH.resolve() and read_json(schema_path) != schema:
        raise ValueError("Supplied schema differs from the checked-in v2 contract")
    Draft202012Validator.check_schema(schema)
    formats = FormatChecker()
    if "date-time" not in formats.checkers:
        raise ValueError("Install jsonschema[format] to enforce RFC 3339 timestamps")
    validator = Draft202012Validator(schema, format_checker=formats)
    errors = [f"{error.json_path}: {error.message}" for error in validator.iter_errors(manifest)]
    if errors:
        raise ValueError("\n".join(errors))

    for field, expected in (("repository", expected_repository), ("commit_sha", expected_commit)):
        if expected is not None and manifest[field] != expected:
            raise ValueError(f"{field} mismatch: expected {expected}, found {manifest[field]}")

    metadata = (root / "manifest.json").stat()
    seen = {(metadata.st_dev, metadata.st_ino)}
    for name, artifact in manifest["artifacts"].items():
        path = artifact_path(root, artifact["path"])
        metadata = path.stat()
        identity = (metadata.st_dev, metadata.st_ino)
        if identity in seen:
            raise ValueError(f"Repeated artifact file: {name}")
        seen.add(identity)
        if metadata.st_size != artifact["size_bytes"]:
            raise ValueError(f"Size mismatch: {name}")
        if calculate_sha256(path) != artifact["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {name}")

    if mode != "structural":
        actual = compatibility_profile(manifest)
        if not isinstance(expected_profile, dict):
            raise ValueError(f"{mode} requires an external expected profile")
        for field, value in actual.items():
            if field not in expected_profile or json.dumps(value, sort_keys=True) != json.dumps(
                expected_profile[field], sort_keys=True
            ):
                raise ValueError(f"Compatibility mismatch: {field}")
    if mode in ("strict", "canonical"):
        docker = manifest["environment"]["docker"]
        if not docker or docker["digest"] != M2_IMAGE_PIN.read_text(encoding="utf-8").strip():
            raise ValueError("Canonical validation requires the pinned M2 Docker image digest")
        approved = expected_profile.get("approved_snapshot_ids")
        if not isinstance(approved, list) or snapshot_id(manifest) not in approved:
            raise ValueError("Snapshot ID is absent from the canonical approval list")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_directory")
    parser.add_argument("schema_path", nargs="?", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--mode", choices=MODES, default="structural")
    parser.add_argument("--expected-repository")
    parser.add_argument("--expected-commit")
    parser.add_argument("--expected-profile", type=Path)
    args = parser.parse_args()
    try:
        profile = read_json(args.expected_profile) if args.expected_profile else None
        manifest = validate_snapshot(
            args.snapshot_directory, args.schema_path, mode=args.mode,
            expected_repository=args.expected_repository, expected_commit=args.expected_commit,
            expected_profile=profile,
        )
    except (ValueError, OSError) as error:
        parser.exit(1, f"Snapshot validation failed: {error}\n")
    print(f"{args.mode} validation passed for {snapshot_id(manifest)}")


if __name__ == "__main__":
    main()
