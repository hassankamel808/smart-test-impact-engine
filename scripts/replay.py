"""
Clean-checkout replay of all five fixes and four arms (review H2, H5).

    git clone https://github.com/psf/black.git black
    python scripts/replay.py --repo black --out replay-out --collect

--collect also runs "pytest --collect-only" on an export of each head, so it
needs pytest and Black's dependencies in this interpreter.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from run_all_experiments import ARMS, FIXES  # noqa: E402
from src import hybrid_selector as hybrid  # noqa: E402
from src.main import export_revision  # noqa: E402


def collect_ids(repo, head, log_path):
    """Exact node IDs pytest collects from an export of the head commit."""

    with tempfile.TemporaryDirectory() as tree:
        export_revision(repo, head, tree)

        # Black writes this file at build time; it does not affect test IDs.
        version = Path(tree) / "src" / "_black_version.py"
        if not version.exists():
            version.write_text('version = "0+replay"\n')

        command = [sys.executable, "-m", "pytest", "--collect-only", "-q",
                   "-p", "no:cacheprovider"]
        process = subprocess.run(
            command, cwd=tree, capture_output=True, text=True,
            env={**os.environ, "PYTHONPATH": str(Path(tree) / "src")},
        )

    log_path.write_text(process.stdout + process.stderr, encoding="utf-8")
    ids = {line for line in process.stdout.splitlines() if "::" in line}

    return process.returncode, ids


def main():
    parser = argparse.ArgumentParser(description="Replay all experiments.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()

    repo, out = Path(args.repo).resolve(), Path(args.out).resolve()

    if out.exists() and any(out.iterdir()):
        sys.exit(f"Output directory is not empty: {out}")

    out.mkdir(parents=True, exist_ok=True)
    summary = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "runs": [],
    }
    failures = 0

    for fix, revisions in FIXES.items():
        base, head = revisions["base"], revisions["head"]
        m4 = ROOT / "experiments" / "m4" / "dynamic-selection" / f"{fix}.json"
        collected = None

        if args.collect:
            code, collected = collect_ids(repo, head, out / f"{fix}.collect.txt")
            if code != 0:
                failures += 1

        for arm in ARMS:
            process = subprocess.run(
                [sys.executable, "-m", "src.run_experiment", "--arm", arm,
                 "--repo", str(repo), "--base", base, "--head", head,
                 "--m4-file", str(m4), "--path-map-file",
                 str(ROOT / "experiments" / "m4" / "path_test_map.json"),
                 "--output-dir", str(out / fix)],
                cwd=ROOT,
            )
            run = {"fix": fix, "arm": arm, "base_commit": base,
                   "head_commit": head, "exit_code": process.returncode}
            arm_dir = out / fix / f"arm_{arm}"
            report = arm_dir / "id_reconciliation.json"

            if process.returncode != 0 or not report.is_file():
                failures += 1
            else:
                run["ids"] = json.loads(report.read_text(encoding="utf-8"))
                bad = any(
                    run["ids"][kind][problem]
                    for kind in ("candidate", "execution")
                    for problem in ("duplicates", "unresolved")
                )

                if collected is not None:
                    listed = set()
                    for name in ("candidate_ids.txt", "selected_ids.txt"):
                        path = arm_dir / name
                        if path.is_file():
                            listed.update(path.read_text("utf-8").splitlines())
                    run["not_collected_by_pytest"] = sorted(listed - collected)
                    run["matches_head_collection"] = (
                        hybrid.inventory_sha256(collected)
                        == run["ids"]["head_inventory_sha256"]
                    )
                    bad = bad or bool(run["not_collected_by_pytest"])
                    bad = bad or not run["matches_head_collection"]

                failures += bool(bad)

            summary["runs"].append(run)

    summary["failures"] = failures
    (out / "replay_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("Failures:", failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
