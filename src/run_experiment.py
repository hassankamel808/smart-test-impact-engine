
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

DEFAULT_M4_DIR = (
    ROOT / "experiments" / "m4" / "dynamic-selection"
)

DEFAULT_INVENTORY_DIR = (
    ROOT / "experiments" / "m4" / "revision-data" / "inventories"
)


DEFAULT_TIMEOUT_SECONDS = 300.0


# =========================================================
# 1. PATH HELPERS
# =========================================================

def resolve_path(value):

    path = Path(value).expanduser()

    return (
        path.resolve()
        if path.is_absolute()
        else (ROOT / path).resolve()
    )


# =========================================================
# 2. COMMAND EXECUTION
# =========================================================

def run_command(command, timeout):
    """Run a stage with a time limit. Returns its exit code."""

    print("\nRunning:")
    print(" ".join(str(arg) for arg in command))

    # The stage's temporary files die with this directory, even if it is killed.
    with tempfile.TemporaryDirectory() as scratch:
        return subprocess.run(
            command,
            cwd=ROOT,
            timeout=timeout,
            env={**os.environ, "TMPDIR": scratch,
                 "TEMP": scratch, "TMP": scratch},
        ).returncode


# =========================================================
# 3. JSON LOADING
# =========================================================

def load_json(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(
            f"File not found: {file_path}"
        )

    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
    ) as file:

        return json.load(file)


# =========================================================
# 4. GIT COMMIT RESOLUTION
# =========================================================

def resolve_git_commit(repo_path, revision):

    process = subprocess.run(
        [
            "git",
            "-C",
            str(repo_path),
            "rev-parse",
            "--verify",
            f"{revision}^{{commit}}",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    if process.returncode != 0:

        raise RuntimeError(
            f"Could not resolve Git revision: {revision}\n"
            f"{process.stderr.strip()}"
        )

    return process.stdout.strip().lower()


# =========================================================
# 5. M4 INPUT VALIDATION
# =========================================================

def validate_m4_inputs(
    m4_file,
    provenance_file,
    inventory_dir,
    repo_path,
    base,
    head,
):

    print("\nValidating M4 experiment inputs...")

    m4_data = load_json(m4_file)
    provenance_data = load_json(provenance_file)

    if not isinstance(m4_data, dict):
        raise ValueError(
            "M4 result must contain a JSON object."
        )

    if not isinstance(provenance_data, dict):
        raise ValueError(
            "M4 provenance must contain a JSON object."
        )

    # -----------------------------------------------------
    # Resolve requested commits
    # -----------------------------------------------------

    expected_base = resolve_git_commit(
        repo_path,
        base,
    )

    expected_head = resolve_git_commit(
        repo_path,
        head,
    )

    # -----------------------------------------------------
    # Compare M4 commits with requested commits
    # -----------------------------------------------------

    m4_base = str(
        m4_data.get("base_commit", "")
    ).lower()

    m4_head = str(
        m4_data.get("head_commit", "")
    ).lower()

    if m4_base != expected_base:

        raise ValueError(
            "M4 Base commit does not match requested Base.\n"
            f"Requested: {expected_base}\n"
            f"M4:        {m4_base}"
        )

    if m4_head != expected_head:

        raise ValueError(
            "M4 Head commit does not match requested Head.\n"
            f"Requested: {expected_head}\n"
            f"M4:        {m4_head}"
        )

    # -----------------------------------------------------
    # Compare Provenance commits
    # -----------------------------------------------------

    provenance_base = str(
        provenance_data.get("base_commit", "")
    ).lower()

    provenance_head = str(
        provenance_data.get("head_commit", "")
    ).lower()

    if provenance_base != expected_base:

        raise ValueError(
            "Provenance Base commit mismatch.\n"
            f"Expected: {expected_base}\n"
            f"Actual:   {provenance_base}"
        )

    if provenance_head != expected_head:

        raise ValueError(
            "Provenance Head commit mismatch.\n"
            f"Expected: {expected_head}\n"
            f"Actual:   {provenance_head}"
        )

    # -----------------------------------------------------
    # Check Inventory directory
    # -----------------------------------------------------

    if not inventory_dir.is_dir():

        raise NotADirectoryError(
            f"M4 Inventory directory not found: {inventory_dir}"
        )

    base_inventory = (
        inventory_dir / f"{expected_base}.txt"
    )

    head_inventory = (
        inventory_dir / f"{expected_head}.txt"
    )

    if not base_inventory.is_file():

        raise FileNotFoundError(
            f"Base Inventory not found: {base_inventory}"
        )

    if not head_inventory.is_file():

        raise FileNotFoundError(
            f"Head Inventory not found: {head_inventory}"
        )

    print("M4 Base commit:", expected_base)
    print("M4 Head commit:", expected_head)

    print("Base Inventory:", base_inventory.name)
    print("Head Inventory:", head_inventory.name)

    print("M4 input validation: PASSED")

    return {
        "base_commit": expected_base,
        "head_commit": expected_head,
        "total_tests": m4_data.get("total_tests"),
        "selected_tests_count": m4_data.get(
            "selected_tests_count"
        ),
    }


# =========================================================
# 6. EXPERIMENT RUNNER
# =========================================================

def main():

    parser = argparse.ArgumentParser(
        description="Complete M3 + Hybrid Experiment Runner"
    )

    parser.add_argument(
        "--arm",
        choices=["A", "B", "C", "D"],
        required=True,
        help="A/B = coverage only, C/D = hybrid; B and D use fallback",
    )

    parser.add_argument(
        "--base",
        required=True,
        help="Base Git commit or revision.",
    )

    parser.add_argument(
        "--head",
        required=True,
        help="Head Git commit or revision.",
    )

    parser.add_argument(
        "--repo",
        required=True,
        help="Target repository path.",
    )

    parser.add_argument(
        "--m4-file",
        required=True,
        help="M4 dynamic selection result JSON.",
    )

    parser.add_argument(
        "--provenance-file",
        default=None,
        help="M4 provenance JSON. Inferred from M4 filename if omitted.",
    )

    parser.add_argument(
        "--inventory-dir",
        default=str(DEFAULT_INVENTORY_DIR),
        help="Directory containing Base and Head inventories.",
    )

    parser.add_argument(
        "--inventory-file",
        default=None,
        help="Optional explicit Head Inventory file.",
    )

    parser.add_argument(
        "--path-map-file",
        required=True,
        help="Path-to-test mapping JSON.",
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing completed result.",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        help="Experiment output directory.",
    )

    parser.add_argument(
        "--analysis-timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Seconds allowed for static analysis; then fallback applies.",
    )

    parser.add_argument(
        "--selection-timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Seconds allowed for selection; then nothing is dispatched.",
    )

    parser.add_argument(
        "--incomplete-policy",
        choices=["full-suite", "refuse"],
        default="full-suite",
        help="What to dispatch when a selection is not execution safe.",
    )

    args = parser.parse_args()

    # -----------------------------------------------------
    # Resolve paths
    # -----------------------------------------------------

    repo_path = resolve_path(args.repo)
    m4_file = resolve_path(args.m4_file)
    path_map_file = resolve_path(args.path_map_file)
    output_dir = resolve_path(args.output_dir)
    inventory_dir = resolve_path(args.inventory_dir)

    provenance_file = (
        resolve_path(args.provenance_file)
        if args.provenance_file
        else m4_file.with_name(
            m4_file.stem + ".provenance.json"
        )
    )

    inventory_file = (
        resolve_path(args.inventory_file)
        if args.inventory_file
        else None
    )

    # -----------------------------------------------------
    # Validate required paths
    # -----------------------------------------------------

    if not repo_path.is_dir():

        raise NotADirectoryError(
            f"Repository not found: {repo_path}"
        )

    # Missing M4 files are handled below: arms B and D fall back.

    if not path_map_file.is_file():

        raise FileNotFoundError(
            f"Path map file not found: {path_map_file}"
        )

    if not inventory_dir.is_dir():

        raise NotADirectoryError(
            f"Inventory directory not found: {inventory_dir}"
        )

    if inventory_file and not inventory_file.is_file():

        raise FileNotFoundError(
            f"Explicit inventory file not found: {inventory_file}"
        )

    # -----------------------------------------------------
    # Prepare output directories
    # -----------------------------------------------------

    arm_dir = output_dir / f"arm_{args.arm}"

    selected_file = (
        output_dir / "selected_tests.json"
    )

    hybrid_file = (
        arm_dir / "hybrid_results.json"
    )

    if hybrid_file.exists() and not args.overwrite:

        raise FileExistsError(
            f"Completed result already exists: {hybrid_file}\n"
            "Use a new --output-dir or pass --overwrite."
        )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    arm_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # An interrupted run must not leave an older dispatch list behind.
    for name in ("selected_ids.txt", "candidate_ids.txt",
                 "hybrid_results.json", "id_reconciliation.json"):
        (arm_dir / name).unlink(missing_ok=True)

    # -----------------------------------------------------
    # Validate M4 before running M3
    # -----------------------------------------------------

    print("\n" + "=" * 60)
    print("M3 + M4 EXPERIMENT")
    print("=" * 60)

    print("Arm:", args.arm)
    print("Repository:", repo_path)
    print("M4 Result:", m4_file)
    print("M4 Provenance:", provenance_file)
    print("Inventory Directory:", inventory_dir)

    try:

        m4_info = validate_m4_inputs(
            m4_file=m4_file,
            provenance_file=provenance_file,
            inventory_dir=inventory_dir,
            repo_path=repo_path,
            base=args.base,
            head=args.head,
        )

    except (OSError, ValueError) as error:

        if args.arm not in {"B", "D"}:
            raise

        print("M4 evidence unusable, fallback will apply:", error)

        m4_info = {
            "base_commit": resolve_git_commit(repo_path, args.base),
            "head_commit": resolve_git_commit(repo_path, args.head),
            "total_tests": None,
            "selected_tests_count": None,
        }

    # -----------------------------------------------------
    # Start complete experiment timer
    # -----------------------------------------------------

    print("\nStarting complete M3 experiment timer...")

    total_start = time.perf_counter()

    # =====================================================
    # STEP 1: RUN STATIC ANALYSIS PHASES 1-4
    # =====================================================

    print("\n" + "=" * 60)
    print("STEP 1: STATIC ANALYSIS")
    print("=" * 60)

    static_start = time.perf_counter()

    use_static = args.arm in {"C", "D"}

    static_failure = None

    if use_static:

        # Evidence from an earlier run must never be read as this one's.
        selected_file.unlink(missing_ok=True)

        static_command = [
            sys.executable,
            "-m",
            "src.main",
            "--repo",
            str(repo_path),
            "--base",
            m4_info["base_commit"],
            "--head",
            m4_info["head_commit"],
            "--output-dir",
            str(output_dir),
            "--inventory",
            str(
                inventory_file
                or inventory_dir / f"{m4_info['head_commit']}.txt"
            ),
            "--base-inventory",
            str(inventory_dir / f"{m4_info['base_commit']}.txt"),
        ]

        try:
            if run_command(static_command, args.analysis_timeout) != 0:
                static_failure = "ANALYSIS_FAILED"

        except subprocess.TimeoutExpired:
            static_failure = "ANALYSIS_TIMEOUT"

        if not static_failure and not selected_file.is_file():
            static_failure = "ANALYSIS_FAILED"

        if static_failure:
            selected_file.unlink(missing_ok=True)
            print("Static analysis unusable:", static_failure)

    static_seconds = (
        time.perf_counter() - static_start
    )

    # =====================================================
    # STEP 2: RUN HYBRID SELECTION
    # =====================================================

    print("\n" + "=" * 60)
    print("STEP 2: HYBRID SELECTION")
    print("=" * 60)

    hybrid_start = time.perf_counter()

    hybrid_command = [
        sys.executable,
        "-m",
        "src.hybrid_selector",
        "--arm",
        args.arm,
        "--m4-file",
        str(m4_file),
        "--provenance-file",
        str(provenance_file),
        "--static-file",
        str(selected_file),
        "--inventory-dir",
        str(inventory_dir),
        "--path-map-file",
        str(path_map_file),
        "--output-dir",
        str(arm_dir),
        "--head-commit",
        m4_info["head_commit"],
        "--base-commit",
        m4_info["base_commit"],
        "--incomplete-policy",
        args.incomplete_policy,
    ]

    if static_failure:

        hybrid_command.extend(["--static-failure", static_failure])

    if inventory_file:

        hybrid_command.extend([
            "--inventory-file",
            str(inventory_file),
        ])

    try:
        hybrid_exit = run_command(hybrid_command, args.selection_timeout)

    except subprocess.TimeoutExpired:
        for name in ("selected_ids.txt", "hybrid_results.json"):
            (arm_dir / name).unlink(missing_ok=True)

        raise RuntimeError(
            "SELECTION_TIMEOUT: nothing may be dispatched from this run."
        )

    # 3 means "completed, but dispatch refused"; the report is still written.
    if hybrid_exit not in (0, 3):
        raise RuntimeError(f"Hybrid selection failed (exit {hybrid_exit}).")

    hybrid_seconds = (
        time.perf_counter() - hybrid_start
    )

    # =====================================================
    # STEP 3: STOP COMPLETE TIMER
    # =====================================================

    total_seconds = (
        time.perf_counter() - total_start
    )

    # =====================================================
    # STEP 4: UPDATE FINAL RESULT
    # =====================================================

    if not hybrid_file.is_file():

        raise FileNotFoundError(
            f"Hybrid result was not generated: {hybrid_file}"
        )

    results = load_json(hybrid_file)

    # Verify that the persisted handoff artifacts match the selector report.
    # This catches stale/mismatched JSON and ID files before publishing results.
    candidate_file = arm_dir / "candidate_ids.txt"
    execution_file = arm_dir / "selected_ids.txt"
    reconciliation_file = arm_dir / "id_reconciliation.json"

    if not candidate_file.is_file():
        raise RuntimeError("Hybrid candidate_ids.txt was not generated.")

    candidate_ids = [
        line.strip()
        for line in candidate_file.read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    ]
    if len(candidate_ids) != len(set(candidate_ids)):
        raise RuntimeError("candidate_ids.txt contains duplicate test IDs.")

    reported_candidates = int(results.get("candidate_tests_count", -1))
    selected_candidates = int(results.get("selected_tests_count", -1))
    if reported_candidates != len(candidate_ids):
        raise RuntimeError(
            "Candidate count mismatch: "
            f"hybrid_results={reported_candidates}, file={len(candidate_ids)}."
        )
    if selected_candidates != len(candidate_ids):
        raise RuntimeError(
            "selected_tests_count must describe candidate selection: "
            f"hybrid_results={selected_candidates}, file={len(candidate_ids)}."
        )

    reported_candidate_ids = {
        item.get("test_id")
        for item in results.get("selected_tests", [])
        if isinstance(item, dict)
    }
    if reported_candidate_ids != set(candidate_ids):
        raise RuntimeError(
            "candidate_ids.txt does not match hybrid_results.selected_tests."
        )

    execution = results.get("execution")
    if not isinstance(execution, dict):
        raise RuntimeError("Hybrid result is missing execution metadata.")

    action = execution.get("action")
    if action == "REFUSE":
        if execution_file.exists():
            raise RuntimeError(
                "Execution was refused but selected_ids.txt exists."
            )
        execution_ids = []
    elif action in {"DISPATCH_SELECTION", "DISPATCH_FULL_SUITE"}:
        if not execution_file.is_file():
            raise RuntimeError(
                "Execution was approved but selected_ids.txt is missing."
            )
        execution_ids = [
            line.strip()
            for line in execution_file.read_text(
                encoding="utf-8-sig"
            ).splitlines()
            if line.strip()
        ]
        if len(execution_ids) != len(set(execution_ids)):
            raise RuntimeError("selected_ids.txt contains duplicate test IDs.")
    else:
        raise RuntimeError(f"Unknown execution action in hybrid result: {action}")

    expected_execution_count = len(execution_ids)
    if execution.get("test_count") != expected_execution_count:
        raise RuntimeError(
            "Execution count mismatch: "
            f"hybrid_results.execution.test_count={execution.get('test_count')}, "
            f"selected_ids.txt={expected_execution_count}."
        )
    if results.get("execution_tests_count") != expected_execution_count:
        raise RuntimeError(
            "execution_tests_count does not match selected_ids.txt."
        )

    decisions = results.get("decisions", [])
    decision_execution_ids = {
        item.get("test_id")
        for item in decisions
        if isinstance(item, dict)
        and item.get("decision") in {"RUN", "RUN_FALLBACK"}
    }
    if decision_execution_ids != set(execution_ids):
        raise RuntimeError(
            "Per-test RUN/RUN_FALLBACK decisions do not match selected_ids.txt."
        )

    if reconciliation_file.is_file():
        reconciliation = load_json(reconciliation_file)
        if reconciliation.get("candidate", {}).get("total") != len(candidate_ids):
            raise RuntimeError("Candidate reconciliation count mismatch.")
        if reconciliation.get("execution", {}).get("total") != len(execution_ids):
            raise RuntimeError("Execution reconciliation count mismatch.")

    results["analysis_seconds"] = round(
        total_seconds,
        6,
    )

    results["static_analysis_seconds"] = round(
        static_seconds,
        6,
    )

    results["hybrid_selection_seconds"] = round(
        hybrid_seconds,
        6,
    )

    results["analysis_time_scope"] = (
        ("Static Phases 1-4 + " if use_static else "")
        + "M4 result loading + "
        "M4 provenance and inventory validation + "
        "Hybrid selection and fallback. "
        "Excludes M4 coverage collection and test execution."
    )

    def portable(path):
        return (
            path.relative_to(ROOT).as_posix()
            if path.is_relative_to(ROOT)
            else path.name
        )

    results["experiment_inputs"] = {
        "repository": repo_path.name,
        "m4_file": portable(m4_file),
        "provenance_file": portable(provenance_file),
        "inventory_dir": portable(inventory_dir),
        "path_map_file": portable(path_map_file),
        "base_commit": m4_info["base_commit"],
        "head_commit": m4_info["head_commit"],
        "m4_total_tests": m4_info["total_tests"],
        "m4_selected_tests_count": (
            m4_info["selected_tests_count"]
        ),
    }

    with open(
        hybrid_file,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            results,
            file,
            indent=4,
            ensure_ascii=False,
        )

    # =====================================================
    # STEP 5: PRINT SUMMARY
    # =====================================================

    print("\n" + "=" * 60)
    print("COMPLETE M3 + HYBRID EXPERIMENT")
    print("=" * 60)

    print("Arm:", args.arm)

    print(
        f"Static Analysis: {static_seconds:.4f} seconds"
    )

    print(
        f"Hybrid Selection: {hybrid_seconds:.4f} seconds"
    )

    print(
        f"Total Analysis: {total_seconds:.4f} seconds"
    )

    print(
        "Inventory validated:",
        results.get("inventory_validation", {}).get(
            "validated",
            False,
        ),
    )

    print(
        "Analysis completeness:",
        results.get("analysis_completeness"),
    )

    print("Execution action:", results["execution"]["action"])
    print("Output:", hybrid_file)

    if hybrid_exit:
        sys.exit(hybrid_exit)


if __name__ == "__main__":

    try:
        main()

    except (
        RuntimeError,
        ValueError,
        OSError,
        json.JSONDecodeError,
    ) as error:

        print("\n" + "=" * 60)
        print("EXPERIMENT FAILED")
        print("=" * 60)
        print(error)

        sys.exit(1)
