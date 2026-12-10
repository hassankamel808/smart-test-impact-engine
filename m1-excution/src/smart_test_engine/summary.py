"""Summary generation (terminal + JSON).

Counts are computed from the decisions themselves. The result source is
assigned by the application, never copied from the engine/fixture.
"""
import json
from pathlib import Path
from typing import Any, Dict, List

from .display import split_decisions


def build_summary(
    result: Dict[str, Any],
    repo: str,
    base: str,
    head: str,
    changed_files: List[str],
    source: str,
) -> Dict[str, Any]:
    selected, skipped = split_decisions(result)
    total = len(selected) + len(skipped)
    reduction = (len(skipped) / total * 100) if total > 0 else 0.0

    warnings: List[str] = []
    claimed = result.get("summary")
    if isinstance(claimed, dict):
        actual = {
            "total_tests": total,
            "selected_tests": len(selected),
            "skipped_tests": len(skipped),
        }
        for key, value in actual.items():
            if key in claimed and claimed[key] != value:
                warnings.append(
                    f"Engine summary says {key}={claimed[key]} but decisions "
                    f"give {value}; using {value}"
                )

    return {
        "result_source": source,
        "is_simulated": source == "mock",
        "status": "success",
        "repository": str(repo),
        "base_sha": base,
        "head_sha": head,
        "changed_files_count": len(changed_files),
        "total_tests": total,
        "selected_tests": len(selected),
        "skipped_tests": len(skipped),
        "selection_reduction_percent": round(reduction, 1),
        "warnings": warnings,
    }


def render_terminal_summary(summary: Dict[str, Any]) -> str:
    bar = "=" * 40
    lines = [
        "",
        bar,
        "TEST IMPACT ENGINE SUMMARY",
        bar,
        f"Repository: {summary['repository']}",
        f"Base: {summary['base_sha']}",
        f"Head: {summary['head_sha']}",
        f"Changed files: {summary['changed_files_count']}",
        "",
        f"Total tests:    {summary['total_tests']}",
        f"Selected:       {summary['selected_tests']}",
        f"Skipped:        {summary['skipped_tests']}",
        "",
        f"Selection reduction: {summary['selection_reduction_percent']:.1f}%",
        "(selection reduction, not execution-time savings)",
        "",
        f"Result source: {summary['result_source'].upper()}",
    ]
    if summary["is_simulated"]:
        lines.append("WARNING: Results are simulated.")
    for warning in summary.get("warnings", []):
        lines.append(f"WARNING: {warning}")
    lines += [f"Status: {summary['status'].upper()}", bar]
    return "\n".join(lines)


def save_summary(summary: Dict[str, Any], output_path: Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=4)
        file.write("\n")
