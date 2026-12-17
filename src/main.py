
import argparse
from pathlib import Path

from src.phase_one.change_detector import run_phase1
from src.phase_two.symbol_analyzer import run_phase2
from src.phase_three.dependency_analyzer import run_phase3
from src.phase_four.static_test_selector import run_phase4


def main():

    parser = argparse.ArgumentParser(
        description="Static Test Impact Engine"
    )

    parser.add_argument("--repo", default="../black")
    parser.add_argument(
        "--base",
        default="0aa7ce6926f097d06e348edf89937d3f770b37f1"
    )
    parser.add_argument("--head", default="HEAD")

    # Optional output directory for each experiment
    parser.add_argument("--output-dir", default=None)

    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    project_root = root.parent

    repo_path = (project_root / args.repo).resolve()

    if args.output_dir:
        output_dir = (project_root / args.output_dir).resolve()
    else:
        output_dir = root / "output"

    output_dir.mkdir(parents=True, exist_ok=True)

    change_report = output_dir / "change_report.json"
    symbol_report = output_dir / "symbol_analysis.json"
    impact_report = output_dir / "impact_report.json"
    selected_report = output_dir / "selected_tests.json"

    print("\n========== STATIC TEST IMPACT ENGINE ==========")
    print(f"Repository: {repo_path}")
    print(f"Base: {args.base}")
    print(f"Head: {args.head}")
    print(f"Output: {output_dir}")

    # Phase 1
    print("\n[1/4] Change Detection")

    run_phase1(
        repo_path,
        args.base,
        args.head,
        change_report
    )

    # Phase 2
    print("\n[2/4] AST Symbol Analysis")

    run_phase2(
        repo_path,
        change_report,
        symbol_report
    )

    # Phase 3
    print("\n[3/4] Dependency Analysis")

    run_phase3(
        repo_path,
        symbol_report,
        impact_report
    )

    # Phase 4
    print("\n[4/4] Static Test Selection")

    result = run_phase4(
        impact_report,
        selected_report
    )

    print("\n========== PIPELINE COMPLETED ==========")
    print(f"Selected tests: {result['selected_tests_count']}")
    print(f"Output: {output_dir}")


if __name__ == "__main__":
    main()
