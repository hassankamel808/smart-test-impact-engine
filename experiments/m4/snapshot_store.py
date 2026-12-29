"""Store immutable v2 coverage snapshots under owner/repository/commit/ID."""

import argparse
import errno
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from validate_snapshot import artifact_path, read_json, snapshot_id, validate_snapshot


def build_snapshot_path(store_root, repository, commit_sha, identifier):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*", repository):
        raise ValueError("Expected lowercase owner/repository")
    if not re.fullmatch(r"[a-f0-9]{40}", commit_sha):
        raise ValueError("Expected lowercase 40-character commit SHA")
    if not re.fullmatch(r"[a-f0-9]{64}", identifier):
        raise ValueError("Expected lowercase 64-character snapshot ID")
    path = Path(store_root).resolve()
    for component in (*repository.split("/"), commit_sha, identifier):
        path = path / component
        if path.is_symlink():
            raise ValueError(f"Symbolic link in store path: {path}")
    return path


def save_snapshot(source_snapshot_dir, store_root):
    source = Path(source_snapshot_dir).resolve()
    manifest = validate_snapshot(source)
    identifier = snapshot_id(manifest)
    destination = build_snapshot_path(
        store_root, manifest["repository"], manifest["commit_sha"], identifier,
    )
    if destination.exists():
        raise FileExistsError(f"Snapshot already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".snapshot-") as temporary:
        staged = Path(temporary)
        paths = ["manifest.json", *(value["path"] for value in manifest["artifacts"].values())]
        for relative in paths:
            target = staged / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(artifact_path(source, relative), target)
        if snapshot_id(validate_snapshot(staged)) != identifier:
            raise ValueError("Snapshot changed while being copied")
        # Published snapshots are nonempty directories. Rename cannot replace one.
        if destination.exists():
            raise FileExistsError(f"Snapshot already exists: {destination}")
        try:
            staged.rename(destination)
        except OSError as error:
            if error.errno in (errno.EEXIST, errno.ENOTEMPTY):
                raise FileExistsError(f"Snapshot already exists: {destination}") from error
            raise
    return destination


def get_snapshot(repository, commit_sha, store_root, identifier, *, expected_profile,
                 validation_mode="compatible"):
    if validation_mode not in ("compatible", "strict", "canonical"):
        raise ValueError("Store retrieval requires compatible or canonical validation")
    directory = build_snapshot_path(store_root, repository, commit_sha, identifier)
    manifest = validate_snapshot(
        directory, mode=validation_mode, expected_repository=repository,
        expected_commit=commit_sha, expected_profile=expected_profile,
    )
    if snapshot_id(manifest) != identifier:
        raise ValueError("Stored manifest does not match requested snapshot ID")
    return directory, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    save = commands.add_parser("save")
    save.add_argument("source")
    save.add_argument("store")
    get = commands.add_parser("get")
    get.add_argument("repository")
    get.add_argument("commit_sha")
    get.add_argument("store")
    get.add_argument("snapshot_id")
    get.add_argument("--expected-profile", required=True, type=Path)
    get.add_argument("--mode", choices=["compatible", "strict", "canonical"], default="compatible")
    args = parser.parse_args()
    try:
        if args.operation == "save":
            print(save_snapshot(args.source, args.store))
        else:
            directory, _ = get_snapshot(
                args.repository, args.commit_sha, args.store, args.snapshot_id,
                expected_profile=read_json(args.expected_profile), validation_mode=args.mode,
            )
            print(directory)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Snapshot store operation failed: {error}\n")


if __name__ == "__main__":
    main()
