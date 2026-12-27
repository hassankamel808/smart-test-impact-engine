"""Record which revisions, inventory and code produced a static analysis."""
import hashlib
import json
import platform
import subprocess
from pathlib import Path


SOURCE_ROOT = Path(__file__).resolve().parent


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def engine_sha256():
    """Identity of the engine source, independent of line endings."""
    digest = hashlib.sha256()

    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        digest.update(path.relative_to(SOURCE_ROOT).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))

    return digest.hexdigest()


def write_manifest(output_path, base_commit, head_commit, phase_reports,
                   inventory_path):
    """Fail if any phase recorded a different revision pair."""

    phases = {}

    for name, path in phase_reports.items():
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        recorded = (data.get("base_commit"), data.get("head_commit"))

        if recorded != (base_commit, head_commit):
            raise ValueError(
                f"Commit mismatch: {name} recorded {recorded}, expected "
                f"{(base_commit, head_commit)}."
            )

        phases[name] = {
            "base_commit": recorded[0],
            "head_commit": recorded[1],
            "file": Path(path).name,
            "sha256": file_sha256(path),
        }

    git = subprocess.run(
        ["git", "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()

    manifest = {
        "base_commit": base_commit,
        "head_commit": head_commit,
        "head_inventory_file_sha256": file_sha256(inventory_path),
        "phases": phases,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "git": git,
        },
        "engine_source_sha256": engine_sha256(),
        # M3 analyses source only; the execution image is recorded by M2.
        "docker_image_digest": None,
    }

    Path(output_path).write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    return manifest
