"""Input validation helpers."""
import subprocess
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable, List, Optional

import typer


def validate_repo(repo: Path) -> None:
    if not repo.exists():
        raise typer.BadParameter(f"Repository does not exist: {repo}", param_hint="--repo")
    if not repo.is_dir():
        raise typer.BadParameter(f"Repository must be a directory: {repo}", param_hint="--repo")


def validate_revision_text(name: str, value: str) -> str:
    value = value.strip()
    if not value:
        raise typer.BadParameter(f"{name} revision must not be empty", param_hint=f"--{name}")
    return value


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True
    )


def validate_git_revisions(repo: Path, base: str, head: str) -> None:
    """Real-engine mode only: repo must be a git repo and revisions must exist."""
    try:
        check = _git(repo, "rev-parse", "--git-dir")
    except FileNotFoundError:
        raise typer.BadParameter("git is not installed or not on PATH")
    if check.returncode != 0:
        raise typer.BadParameter(f"Not a Git repository: {repo}", param_hint="--repo")
    for name, rev in (("base", base), ("head", head)):
        res = _git(repo, "cat-file", "-e", f"{rev}^{{commit}}")
        if res.returncode != 0:
            raise typer.BadParameter(
                f"{name} revision '{rev}' is not a valid commit in {repo}",
                param_hint=f"--{name}",
            )


def _check_path(raw: str) -> str:
    if "\x00" in raw:
        raise typer.BadParameter(f"Malformed changed-file path: {raw!r}")
    if PurePosixPath(raw).is_absolute() or PureWindowsPath(raw).is_absolute():
        raise typer.BadParameter(
            f"Changed-file paths must be relative to the repository: {raw}"
        )
    if ".." in PurePosixPath(raw.replace("\\", "/")).parts:
        raise typer.BadParameter(f"Changed-file path must not contain '..': {raw}")
    return raw


def collect_changed_files(
    direct: Optional[Iterable[str]], file_path: Optional[Path]
) -> List[str]:
    """Merge --changed-file values and --changed-files-file lines.

    Blank entries are dropped, duplicates removed (order preserved).
    """
    raw: List[str] = list(direct or [])
    if file_path is not None:
        if not file_path.exists():
            raise typer.BadParameter(
                f"Changed-files file does not exist: {file_path}",
                param_hint="--changed-files-file",
            )
        if not file_path.is_file():
            raise typer.BadParameter(
                f"Changed-files path is not a file: {file_path}",
                param_hint="--changed-files-file",
            )
        try:
            raw.extend(file_path.read_text(encoding="utf-8").splitlines())
        except UnicodeDecodeError:
            raise typer.BadParameter(
                f"Changed-files file is not valid UTF-8 text: {file_path}",
                param_hint="--changed-files-file",
            )

    result: List[str] = []
    seen = set()
    for item in raw:
        item = item.strip()
        if not item:
            continue
        _check_path(item)
        if item not in seen:
            seen.add(item)
            result.append(item)
    if not result:
        raise typer.BadParameter(
            "No changed files provided. Use --changed-file and/or --changed-files-file."
        )
    return result
