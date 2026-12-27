"""Phase 2: AST symbol analysis for changed Python files."""
import argparse
import json
from pathlib import Path



from .report_reader import read_report
from .git_reader import get_file_content
from .symbol_extractor import extract_symbols, module_level_fingerprint
from .symbol_comparator import compare_symbols


def analyze_file(repo_path, base_commit, head_commit, change):
    path = change["path"]
    status = change["status"]
    old_path = change.get("old_path") or path
    new_path = change.get("new_path") or path

    if not path.lower().endswith(".py") and not old_path.lower().endswith(".py") and not new_path.lower().endswith(".py"):
        return {"file": path, "status": status, "skipped": True, "reason": "Not a Python file"}



    if status == "added":
        base_source = None
        head_source = get_file_content(repo_path, head_commit, new_path)
    elif status == "deleted":
        base_source = get_file_content(repo_path, base_commit, old_path)
        head_source = None
    elif status == "renamed":
        base_source = get_file_content(repo_path, base_commit, old_path)
        head_source = get_file_content(repo_path, head_commit, new_path)
    else:
        base_source = get_file_content(repo_path, base_commit, path)
        head_source = get_file_content(repo_path, head_commit, path)

    base_symbols, base_error = extract_symbols(base_source) if base_source is not None else ({}, None)
    head_symbols, head_error = extract_symbols(head_source) if head_source is not None else ({}, None)



    errors = [error for error in (base_error, head_error) if error]
    if base_source is None and status not in {"added", "renamed"}:
        errors.append(f"Could not read file from Base commit: {old_path}")
    if head_source is None and status not in {"deleted"}:
        errors.append(f"Could not read file from Head commit: {new_path}")

    # Git output is decoded with replacement characters, which would hide it.
    if any(
        source is not None and "\ufffd" in source
        for source in (base_source, head_source)
    ):
        errors.append(f"File is not valid UTF-8: {path}")

    result = {
        "file": path,
        "status": status,
        "symbols": compare_symbols(base_symbols, head_symbols),
    }
    # Constants, imports and other module-level code have no symbol of their own.
    result["module_level_changed"] = (
        base_source is not None
        and head_source is not None
        and module_level_fingerprint(base_source)
        != module_level_fingerprint(head_source)
    )
    if errors:
        result["errors"] = errors
    if status == "renamed":
        result["old_path"] = old_path
        result["new_path"] = new_path
    return result



def run_phase2(repo_path, report_path, output_path):

    base_commit, head_commit, changes = read_report(
        str(report_path)
    )

    results = [
        analyze_file(
            repo_path,
            base_commit,
            head_commit,
            change
        )
        for change in changes
    ]

    analyzed = sum(
        1 for item in results if not item.get("skipped")
    )

    skipped = sum(
        1 for item in results if item.get("skipped")
    )

    output = {
        "base_commit": base_commit,
        "head_commit": head_commit,
        "files_total": len(results),
        "files_analyzed": analyzed,
        "files_skipped": skipped,
        "results": results,
    }

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Phase 2 completed.")
    print(f"Files analyzed: {analyzed}")
    print(f"Files skipped: {skipped}")
    print(f"Report saved to: {output_path}")

    return output
