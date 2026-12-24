"""
Run one selection in a pinned Docker image and keep the evidence (review H6).

NOT YET RUN AGAINST M2's RUNNER. The image name, its installed packages and the
restrictions below need M2's confirmation.

    python scripts/execute_in_image.py --result arm_D/hybrid_results.json \
        --repo black --image NAME@sha256:DIGEST --out evidence/fix-5666-D
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import hybrid_selector as hybrid  # noqa: E402
from src.main import export_revision  # noqa: E402


def load_dispatch(result_path):
    """The IDs that may be run, or ValueError. Never falls back to candidates."""

    result_path = Path(result_path)
    result = json.loads(result_path.read_text(encoding="utf-8"))
    execution = result.get("execution") or {}

    if execution.get("action") not in (
        "DISPATCH_SELECTION", "DISPATCH_FULL_SUITE"
    ):
        raise ValueError("This result is not dispatchable.")

    text = (result_path.parent / "selected_ids.txt").read_text("utf-8")
    ids = text.split("\n")[:-1]

    if (
        not ids
        or len(ids) != execution["test_count"]
        or hybrid.inventory_sha256(ids) != execution["ids_sha256"]
    ):
        raise ValueError("selected_ids.txt does not match the result.")

    return result, ids


def docker_command(image, tree, evidence, ids):
    if "@sha256:" not in image and not image.startswith("sha256:"):
        raise ValueError("The image must be pinned by digest.")

    return [
        "docker", "run", "--rm", "--network", "none",
        "-v", f"{tree}:/work", "-v", f"{evidence}:/evidence",
        "-v", f"{ROOT / 'scripts'}:/plugins:ro",
        "-w", "/work",
        "-e", "PYTHONPATH=/work/src:/plugins",
        "-e", "EXECUTED_IDS_FILE=/evidence/executed_ids.json",
        image, "python", "-m", "pytest", "-p", "record_ids_plugin",
        "-p", "no:cacheprovider", "--junitxml=/evidence/junit.xml", *ids,
    ]


def main():
    parser = argparse.ArgumentParser(description="Execute a selection.")
    parser.add_argument("--result", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=float, default=1800)
    args = parser.parse_args()

    result, ids = load_dispatch(args.result)
    evidence = Path(args.out).resolve()
    evidence.mkdir(parents=True, exist_ok=False)

    with tempfile.TemporaryDirectory() as tree:
        export_revision(args.repo, result["head_commit"], tree)
        version = Path(tree) / "src" / "_black_version.py"
        if not version.exists():
            version.write_text('version = "0+replay"\n')

        command = docker_command(args.image, tree, evidence, ids)
        exit_code = subprocess.run(command, timeout=args.timeout).returncode

    executed_file = evidence / "executed_ids.json"
    executed = (
        json.loads(executed_file.read_text("utf-8"))
        if executed_file.is_file() else []
    )
    record = {
        "base_commit": result["base_commit"],
        "head_commit": result["head_commit"],
        "arm_id": result["arm_id"],
        "image": args.image,
        "command": command,
        "exit_code": exit_code,
        "requested_test_ids": ids,
        "executed_test_ids": executed,
        "unresolved_ids": sorted(set(ids) - set(executed)),
    }
    (evidence / "execution_record.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8"
    )
    sys.exit(exit_code or bool(record["unresolved_ids"]))


if __name__ == "__main__":
    main()
