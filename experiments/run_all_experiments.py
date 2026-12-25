
import argparse
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

REPO = "e-commerce"
PATH_MAP = "experiments/m4/path_test_map.json"
ARMS = ["A", "B", "C", "D"]
RUN_ID = time.strftime("%Y%m%d-%H%M%S")
FIXES = {
    "fix-5687": {
        "base": "8f4a058eeb2c664ef1cc2847d3882fc4a82fe3fa",
        "head": "0aa7ce6926f097d06e348edf89937d3f770b37f1",
    },
    "fix-5619": {
        "base": "ca3def85254274624c2e3909c9e36f832bb0cd05",
        "head": "e6928088181fb55872fa9013383a4834002c20bf",
    },
    "fix-5666": {
        "base": "a2673740565ec4c29a265c74ea93a2e6da2db79b",
        "head": "4799e3405c070545855722647cbc965eb527b41e",
    },
    "fix-5683": {
        "base": "4724f13b7c6e246fc015d809f14b3de605819496",
        "head": "cf3e0938971fc5cd0d71e7b696e86a6fb953332a",
    },
    "fix-5686": {
        "base": "57482969ff77a50188f7e29030bf5da37bcb6c5a",
        "head": "0b5c7a41467e4090a366afc4c2bae701e6ede31e",
    },
}


def run_experiment(fix_id, fix_data, arm, repo=REPO):
    print("\n" + "=" * 65)
    print(f"Running {fix_id} - Arm {arm}")
    print("=" * 65)

    m4_file = (
        ROOT / "experiments" / "m4" /
        "dynamic-selection" / f"{fix_id}.json"
    )

    provenance_file = (
        ROOT / "experiments" / "m4" /
        "dynamic-selection" / f"{fix_id}.provenance.json"
    )

    path_map_file = ROOT / PATH_MAP

    output_dir = (
        ROOT / "experiments" / "m3" / "evaluation" / RUN_ID / fix_id
    )

    required_files = [
        m4_file,
        provenance_file,
        path_map_file,
    ]

    for file_path in required_files:
        if not file_path.is_file():
            raise FileNotFoundError(
                f"Required file not found: {file_path}"
            )

    command = [
        sys.executable,
        str(ROOT / "src" / "run_experiment.py"),
        "--arm", arm,
        "--base", fix_data["base"],
        "--head", fix_data["head"],
        "--repo", repo,
        "--m4-file", str(m4_file),
        "--provenance-file", str(provenance_file),
        "--path-map-file", str(path_map_file),
        "--output-dir", str(output_dir),
    ]

    subprocess.run(
        command,
        cwd=ROOT,
        check=True
    )

    print(f"\nCompleted: {fix_id} - Arm {arm}")


def main():
    parser = argparse.ArgumentParser(description="Run all fixes and arms.")
    parser.add_argument("--repo", default=REPO, help="Black clone.")
    repo = parser.parse_args().repo

    total_experiments = len(FIXES) * len(ARMS)
    completed = 0
    failed = []

    print("\n========== ALL HYBRID EXPERIMENTS ==========")
    print(f"Fixes: {len(FIXES)}")
    print("Arms:", ", ".join(ARMS))
    print(f"Total experiments: {total_experiments}")

    for fix_id, fix_data in FIXES.items():
        for arm in ARMS:
            try:
                run_experiment(
                    fix_id,
                    fix_data,
                    arm,
                    repo
                )

                completed += 1

            except subprocess.CalledProcessError as error:
                failed.append({
                    "fix": fix_id,
                    "arm": arm,
                    "error": str(error),
                })

                print(
                    f"\nFAILED: {fix_id} - Arm {arm}"
                )

            except Exception as error:
                failed.append({
                    "fix": fix_id,
                    "arm": arm,
                    "error": str(error),
                })

                print(
                    f"\nFAILED: {fix_id} - Arm {arm}: {error}"
                )

    print("\n" + "=" * 65)
    print("========== FINAL EXPERIMENT SUMMARY ==========")
    print("=" * 65)

    print(f"Total: {total_experiments}")
    print(f"Completed: {completed}")
    print(f"Failed: {len(failed)}")

    if failed:
        print("\nFailed experiments:")

        for item in failed:
            print(
                f"- {item['fix']} | Arm {item['arm']} "
                f"| {item['error']}"
            )

    if failed:
        sys.exit(1)

    print(
        "\nResults directory:",
        ROOT / "experiments" / "m3" / "evaluation" / RUN_ID
    )


if __name__ == "__main__":
    main()
