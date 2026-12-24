
import argparse
import io
import subprocess
import tarfile
import tempfile
from pathlib import Path

from src.changed_symbols import export_changed_symbols
from src.run_manifest import write_manifest
from src.phase_one.change_detector import run_phase1
from src.phase_two.symbol_analyzer import run_phase2
from src.phase_three.dependency_analyzer import run_phase3
from src.phase_four.static_test_selector import run_phase4


ROOT = Path(__file__).resolve().parent.parent


def resolve_path(value):
    path = Path(value).expanduser()

    return (
        path.resolve()
        if path.is_absolute()
        else (ROOT / path).resolve()
    )


def export_revision(repo_path, commit, destination):
    """Write one commit to a directory without touching the working tree."""

    archive = subprocess.run(
        ["git", "-C", str(repo_path), "archive", "--format=tar", commit],
        capture_output=True,
        check=True,
    ).stdout

    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(destination, filter="data")


def main():

    parser = argparse.ArgumentParser(
        description="Static Test Impact Engine - M3"
    )

    parser.add_argument(
        "--repo",
        required=True,
        help="Target repository path."
    )

    parser.add_argument(
        "--base",
        required=True,
        help="Base Git commit."
    )

    parser.add_argument(
        "--head",
        required=True,
        help="Head Git commit."
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        help="Static analysis output directory."
    )

    parser.add_argument(
        "--inventory",
        default=str(
            ROOT / "experiments" / "m3" / "inputs" / "test_inventory.txt"
        ),
        help="Canonical pytest inventory of the HEAD revision."
    )

    parser.add_argument(
        "--base-inventory",
        default=None,
        help="Inventory of the BASE revision, used to find new tests."
    )

    args = parser.parse_args()

    repo_path = resolve_path(args.repo)
    output_dir = resolve_path(args.output_dir)

    if not repo_path.is_dir():
        raise NotADirectoryError(
            f"Repository not found: {repo_path}"
        )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    print("\n========== M3 STATIC ANALYSIS ==========")

    print("Repository:", repo_path)
    print("Base:", args.base)
    print("Head:", args.head)
    print("Output:", output_dir)

    # -----------------------------------------------------
    # PHASE 1: CHANGE DETECTION
    # -----------------------------------------------------

    print("\n========== PHASE 1: CHANGE DETECTION ==========")

    change_report = output_dir / "change_report.json"

    changes = run_phase1(
        repo_path,
        args.base,
        args.head,
        change_report
    )

    # -----------------------------------------------------
    # PHASE 2: AST SYMBOL ANALYSIS
    # -----------------------------------------------------

    print("\n========== PHASE 2: SYMBOL ANALYSIS ==========")

    symbol_report = output_dir / "symbol_analysis.json"

    run_phase2(
         repo_path,
        change_report,
        symbol_report
    )

    export_changed_symbols(
        symbol_report,
        output_dir / "changed_symbols.json"
    )

    # -----------------------------------------------------
    # PHASE 3: DEPENDENCY ANALYSIS
    # -----------------------------------------------------

    print("\n========== PHASE 3: DEPENDENCY ANALYSIS ==========")

    impact_report = output_dir / "impact_report.json"

    with tempfile.TemporaryDirectory() as head_tree:

        export_revision(repo_path, changes["head_commit"], head_tree)

        run_phase3(
            head_tree,
            symbol_report,
            impact_report
        )

        # -------------------------------------------------
        # PHASE 4: STATIC TEST SELECTION
        # -------------------------------------------------

        print("\n========== PHASE 4: STATIC TEST SELECTION ==========")

        selected_report = output_dir / "selected_tests.json"

        run_phase4(
            impact_report_path=impact_report,
            inventory_path=resolve_path(args.inventory),
            output_path=selected_report,
            repo_root=Path(head_tree).resolve(),
            symbol_report_path=symbol_report,
            base_inventory_path=(
                resolve_path(args.base_inventory)
                if args.base_inventory
                else None
            )
        )

    write_manifest(
        output_dir / "run_manifest.json",
        changes["base_commit"],
        changes["head_commit"],
        {
            "phase1": change_report,
            "phase2": symbol_report,
            "phase3": impact_report,
            "phase4": selected_report,
        },
        resolve_path(args.inventory),
    )

    print("\n========== M3 STATIC ANALYSIS COMPLETED ==========")

    print("Change Report:", change_report)
    print("Symbol Report:", symbol_report)
    print("Impact Report:", impact_report)
    print("Selected Tests:", selected_report)


if __name__ == "__main__":
    main()
