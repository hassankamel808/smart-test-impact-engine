"""Measure repeated suite and mode.py diagnostic selection costs in M2's image."""

import argparse
import json
import subprocess
import time
from pathlib import Path

from mapping import fallback_set, footprints, mapping_rows
from snapshot_store import get_snapshot, save_snapshot
from validate_snapshot import compatibility_profile, read_json, snapshot_id, validate_snapshot

ROOT = Path(__file__).resolve().parent
DIGEST = ROOT / "../../m2-execution/docker/IMAGE_DIGEST.txt"
IMAGE = "black-ref:0aa7ce6"
CHANGED = "src/black/mode.py"


def timed(function, *arguments):
    start = time.perf_counter()
    value = function(*arguments)
    return value, time.perf_counter() - start


def run_suite(output, digest, selected_file=None):
    output.mkdir(mode=0o1777)
    output.chmod(0o1777)
    restrictions = [
        "--platform", "linux/amd64", "--user", "10001:10001", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--network", "none",
        "--memory", "2g", "--memory-swap", "2g", "--cpus", "2", "--pids-limit", "512",
        "--read-only", "--tmpfs", "/tmp:rw,size=256m",
        "-v", f"{output}:/out",
    ]
    pytest_arguments = ["-p", "no:cacheprovider", "--junitxml=/out/junit.xml", "-q"]
    if selected_file is not None:
        restrictions.extend(["-v", f"{selected_file}:/m4-selected.txt:ro"])
        # Use explicit arguments so pytest executes exactly the exported node IDs.
        entry = ["python", "-c",
                 "import pathlib,sys,pytest;"
                 "ids=pathlib.Path('/m4-selected.txt').read_text().splitlines();"
                 "sys.exit(pytest.main(sys.argv[1:]+ids))", *pytest_arguments]
    else:
        entry = ["pytest", *pytest_arguments]
    with (output / "suite.log").open("w", encoding="utf-8") as log:
        subprocess.run(["docker", "run", "--rm", "--pull=never", *restrictions, digest, *entry],
                       stdout=log, stderr=subprocess.STDOUT, check=True)


def select(snapshot_path, manifest):
    """File-level coverage selection for CHANGED, plus the shared mandatory fallback (mapping.py)."""
    rows = mapping_rows(snapshot_path, manifest)
    inventory = {row["test_id"] for row in rows}
    selected = {node for node, paths in footprints(rows).items() if CHANGED in paths}
    selected |= set(fallback_set(rows))
    return sorted(selected or inventory)


def measure(directory, repeat_count):
    digest = DIGEST.read_text(encoding="utf-8").strip()
    actual = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True,
    ).strip()
    if actual != digest:
        raise ValueError(f"M2 image mismatch: {actual}")
    directory.mkdir()
    for number in range(1, repeat_count + 1):
        run = directory / f"repeat-{number:02}"
        run.mkdir()
        _, full = timed(run_suite, run / "full", digest)
        candidate = run / "snapshot"
        start = time.perf_counter()
        subprocess.run(["bash", str(ROOT / "run_snapshot.sh"), str(candidate)], check=True)
        collection_wall = time.perf_counter() - start

        manifest = validate_snapshot(candidate)
        profile = compatibility_profile(manifest)
        store = run / "store"
        _, storage = timed(save_snapshot, candidate, store)
        start = time.perf_counter()
        snapshot_path, stored = get_snapshot(
            manifest["repository"], manifest["commit_sha"], store, snapshot_id(manifest),
            expected_profile=profile,
        )
        retrieval = time.perf_counter() - start
        selected, analysis = timed(select, snapshot_path, stored)
        selected_file = run / "selected.txt"
        selected_file.write_text("\n".join(selected) + "\n", encoding="utf-8")
        _, selected_wall = timed(run_suite, run / "selected", digest, selected_file)
        details = read_json(candidate / "timings.json")
        warm = retrieval + analysis + selected_wall
        result = {
            "image_id": digest, "revision_sha": manifest["commit_sha"], "changed_file_scenario": CHANGED,
            "selected_count": len(selected), "snapshot_id": snapshot_id(manifest),
            "full_suite_without_coverage_wall_s": full, "collection_pipeline_wall_s": collection_wall,
            "collect_only_s": details["collection"], "full_suite_with_coverage_s": details["coverage"],
            "export_s": details["export"], "save_s": storage, "retrieve_s": retrieval,
            "selector_analysis_s": analysis, "selected_execution_wall_s": selected_wall,
            "warm_end_to_end_s": warm, "cold_end_to_end_s": collection_wall + storage + warm,
        }
        (run / "measurement.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8",
        )
        print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("Use at least two repeats")
    measure(args.directory.resolve(), args.repeats)


if __name__ == "__main__":
    main()
