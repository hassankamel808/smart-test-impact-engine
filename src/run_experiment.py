
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def resolve_path(value):
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def run_command(command):
    subprocess.run(
        command,
        cwd=ROOT,
        check=True
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--arm", choices=["C", "D"], required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--m4-file", required=True)
    parser.add_argument("--path-map-file", required=True)
    parser.add_argument("--output-dir", required=True)

    args = parser.parse_args()

    repo_path = resolve_path(args.repo)
    m4_file = resolve_path(args.m4_file)
    path_map_file = resolve_path(args.path_map_file)
    output_dir = resolve_path(args.output_dir)

    if not repo_path.is_dir():
        raise NotADirectoryError(f"Repository not found: {repo_path}")

    if not m4_file.is_file():
        raise FileNotFoundError(f"M4 results file not found: {m4_file}")

    if not path_map_file.is_file():
        raise FileNotFoundError(f"Path map file not found: {path_map_file}")

    arm_dir = output_dir / f"arm_{args.arm}"

    selected_file = output_dir / "selected_tests.json"
    hybrid_file = arm_dir / "hybrid_results.json"

    output_dir.mkdir(parents=True, exist_ok=True)
    arm_dir.mkdir(parents=True, exist_ok=True)

    print("\nStarting complete M3 experiment timer...")

    total_start = time.perf_counter()

    # 1. Run Static Analysis Phases 1-4
    static_start = time.perf_counter()

    run_command([
        sys.executable,
        "-m", "src.main",
        "--repo", str(repo_path),
        "--base", args.base,
        "--head", args.head,
        "--output-dir", str(output_dir)
    ])

    static_seconds = time.perf_counter() - static_start

    # 2. Run Hybrid Selection
    hybrid_start = time.perf_counter()

    run_command([
        sys.executable,
        "-m", "src.hybrid_selector",
        "--arm", args.arm,
        "--m4-file", str(m4_file),
        "--static-file", str(selected_file),
        "--path-map-file", str(path_map_file),
        "--output-dir", str(arm_dir)
    ])

    hybrid_seconds = time.perf_counter() - hybrid_start

    # 3. Stop the complete timer
    total_seconds = time.perf_counter() - total_start

    # 4. Update the final result
    with open(hybrid_file, "r", encoding="utf-8-sig") as file:
        results = json.load(file)

    results["analysis_seconds"] = round(total_seconds, 6)
    results["static_analysis_seconds"] = round(static_seconds, 6)
    results["hybrid_selection_seconds"] = round(hybrid_seconds, 6)

    results["analysis_time_scope"] = (
        "Static Phases 1-4 + M4 result loading + "
        "Hybrid selection and fallback. "
        "Excludes M4 coverage collection and test execution."
    )

    with open(hybrid_file, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    print("\n========== COMPLETE M3 TIMING ==========")
    print(f"Static Analysis: {static_seconds:.4f} seconds")
    print(f"Hybrid Selection: {hybrid_seconds:.4f} seconds")
    print(f"Total Analysis: {total_seconds:.4f} seconds")
    print(f"Updated: {hybrid_file}")


if __name__ == "__main__":
    main()
