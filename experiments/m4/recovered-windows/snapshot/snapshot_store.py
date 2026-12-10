
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


EXPECTED_TEST_SCOPE = "regular (no_jupyter)"


def get_repository_parts(repository):
    """Validate and split an owner/repository identity."""
    if not isinstance(repository, str):
        raise ValueError("Repository must be a string.")

    parts = repository.strip("/").split("/")

    if len(parts) != 2 or any(
        not part
        or part in (".", "..")
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", part)
        for part in parts
    ):
        raise ValueError(
            "Repository must use the owner/repository format."
        )

    return parts[0], parts[1]


def validate_commit_sha(commit_sha):
    """Check that the commit SHA is a valid 40-character SHA."""
    if not isinstance(commit_sha, str) or not re.fullmatch(
        r"[a-fA-F0-9]{40}", commit_sha
    ):
        raise ValueError("Invalid commit SHA.")


def make_profile_name(profile):
    """Convert a profile into a safe directory name."""
    if not isinstance(profile, str) or not profile.strip():
        raise ValueError("Snapshot profile cannot be empty.")

    profile_name = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "-",
        profile.strip(),
    ).strip("-")

    if not profile_name or profile_name in (".", ".."):
        raise ValueError("Invalid snapshot profile.")

    return profile_name.lower()


def load_manifest(snapshot_dir):
    """Load a snapshot manifest."""
    manifest_path = Path(snapshot_dir) / "manifest.json"

    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Manifest not found: {manifest_path}"
        )

    with manifest_path.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        return json.load(file)


def get_snapshot_profile(manifest, requested_profile=None):
    """Get the profile from an argument or the manifest test scope."""
    if requested_profile:
        return make_profile_name(requested_profile)

    configuration = manifest.get("test_configuration", {})
    scope = configuration.get("scope")

    if not scope:
        raise ValueError(
            "Manifest does not contain a test scope. "
            "Specify a profile explicitly."
        )

    return make_profile_name(scope)


def validate_stored_snapshot(
    snapshot_dir,
    repository,
    commit_sha,
    expected_scope=None,
    mode="structural",
):
    """Run the standalone snapshot validator."""
    project_root = Path(__file__).resolve().parent

    validator_script = project_root / "validate_snapshot.py"
    schema_path = project_root / "coverage-snapshot-schema.json"

    if not validator_script.is_file():
        raise FileNotFoundError(
            f"Validator not found: {validator_script}"
        )

    if not schema_path.is_file():
        raise FileNotFoundError(
            f"Schema not found: {schema_path}"
        )

    command = [
        sys.executable,
        str(validator_script),
        str(Path(snapshot_dir).resolve()),
        str(schema_path),
        "--mode",
        mode,
        "--expected-commit",
        commit_sha,
        "--expected-repository",
        repository,
    ]

    if expected_scope:
        command.extend([
            "--expected-scope",
            expected_scope,
        ])

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
    )

    if result.stdout:
        print(result.stdout.strip())

    if result.stderr:
        print(result.stderr.strip())

    if result.returncode != 0:
        raise ValueError(
            f"Snapshot validation failed in {mode} mode."
        )


def build_snapshot_path(
    store_root,
    repository,
    commit_sha,
    profile,
):
    """Build a path using owner, repository, commit, and profile."""
    owner, repo = get_repository_parts(repository)
    validate_commit_sha(commit_sha)

    return (
        Path(store_root).resolve()
        / owner
        / repo
        / commit_sha.lower()
        / make_profile_name(profile)
    )


def save_snapshot(
    source_snapshot_dir,
    store_root,
    requested_profile=None,
):
    """Validate and save a snapshot without overwriting existing data."""
    source = Path(source_snapshot_dir).resolve()
    store_root = Path(store_root).resolve()

    if not source.is_dir():
        raise FileNotFoundError(
            f"Source snapshot directory not found: {source}"
        )

    manifest = load_manifest(source)

    repository = manifest.get("repository")
    commit_sha = manifest.get("commit_sha")

    if not repository or not commit_sha:
        raise ValueError(
            "Manifest must contain repository and commit_sha."
        )

    get_repository_parts(repository)
    validate_commit_sha(commit_sha)

    profile = get_snapshot_profile(
        manifest,
        requested_profile,
    )

    destination = build_snapshot_path(
        store_root,
        repository,
        commit_sha,
        profile,
    )

    if source == destination:
        raise ValueError(
            "Source and destination are the same directory."
        )

    if destination.exists():
        raise FileExistsError(
            f"Snapshot already exists and will not be overwritten: "
            f"{destination}"
        )

    # Validate the source before copying.
    print("Validating source snapshot before saving...")

    validate_stored_snapshot(
        source,
        repository,
        commit_sha,
        mode="structural",
    )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Copy into a temporary staging directory.
    # The final destination is created only after validation succeeds.
    with tempfile.TemporaryDirectory(
        prefix=".snapshot-staging-",
        dir=destination.parent,
    ) as temporary_directory:

        staged_snapshot = (
            Path(temporary_directory) / "snapshot"
        )

        shutil.copytree(
            source,
            staged_snapshot,
        )

        print("Validating copied snapshot...")

        validate_stored_snapshot(
            staged_snapshot,
            repository,
            commit_sha,
            mode="structural",
        )

        if destination.exists():
            raise FileExistsError(
                f"Snapshot already exists: {destination}"
            )

        staged_snapshot.rename(destination)

    print("Snapshot saved and validated successfully.")

    return destination


def get_snapshot(
    repository,
    commit_sha,
    store_root,
    expected_scope=EXPECTED_TEST_SCOPE,
    requested_profile=None,
    validation_mode="compatible",
):
    """Find and validate a snapshot before returning it."""
    get_repository_parts(repository)
    validate_commit_sha(commit_sha)

    profile = (
        make_profile_name(requested_profile)
        if requested_profile
        else make_profile_name(expected_scope)
    )

    snapshot_dir = build_snapshot_path(
        store_root,
        repository,
        commit_sha,
        profile,
    )

    if not snapshot_dir.is_dir():
        raise FileNotFoundError(
            f"No snapshot found for {repository}, "
            f"commit {commit_sha}, profile {profile}."
        )

    manifest = load_manifest(snapshot_dir)

    if manifest.get("repository") != repository:
        raise ValueError(
            "Repository mismatch in snapshot manifest."
        )

    actual_commit = manifest.get("commit_sha")

    if not isinstance(actual_commit, str) or (
        actual_commit.lower() != commit_sha.lower()
    ):
        raise ValueError(
            "Commit SHA mismatch in snapshot manifest."
        )

    # Validate before returning the snapshot.
    validate_stored_snapshot(
        snapshot_dir,
        repository,
        commit_sha,
        expected_scope=expected_scope,
        mode=validation_mode,
    )

    print("Snapshot retrieved and validated successfully.")

    return snapshot_dir, manifest


def main():
    parser = argparse.ArgumentParser(
        description="Coverage Snapshot Store"
    )

    subparsers = parser.add_subparsers(
        dest="operation",
        required=True,
    )

    # Save command.
    save_parser = subparsers.add_parser("save")

    save_parser.add_argument("source_snapshot")
    save_parser.add_argument("store_root")

    save_parser.add_argument(
        "--profile",
        help="Optional snapshot profile name.",
    )

    # Retrieve command.
    get_parser = subparsers.add_parser("get")

    get_parser.add_argument("repository")
    get_parser.add_argument("commit_sha")
    get_parser.add_argument("store_root")

    get_parser.add_argument(
        "--scope",
        default=EXPECTED_TEST_SCOPE,
        help="Expected test scope.",
    )

    get_parser.add_argument(
        "--profile",
        help="Optional snapshot profile name.",
    )

    get_parser.add_argument(
        "--mode",
        choices=["structural", "compatible", "strict"],
        default="compatible",
        help="Validation mode.",
    )

    args = parser.parse_args()

    try:
        if args.operation == "save":
            result = save_snapshot(
                args.source_snapshot,
                args.store_root,
                args.profile,
            )

            print(f"Stored at: {result}")

        elif args.operation == "get":
            snapshot_dir, manifest = get_snapshot(
                args.repository,
                args.commit_sha,
                args.store_root,
                args.scope,
                args.profile,
                args.mode,
            )

            print(f"Snapshot directory: {snapshot_dir}")
            print(f"Repository: {manifest['repository']}")
            print(f"Commit: {manifest['commit_sha']}")
            print(f"Status: {manifest['validity']['status']}")

    except (
        ValueError,
        FileNotFoundError,
        FileExistsError,
        OSError,
        json.JSONDecodeError,
    ) as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
