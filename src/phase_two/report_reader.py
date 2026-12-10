
"""Read Phase 1 change_report.json and normalize its contents."""

import json
from pathlib import Path


def read_report(report_path):
    report_path = Path(report_path)

    # 1. Read JSON report
    with report_path.open("r", encoding="utf-8") as f:
        report = json.load(f)

    # 2. Extract Base and Head commits
    base_commit = (
        report.get("base_commit")
        or report.get("base_sha")
        or report.get("base")
    )

    head_commit = (
        report.get("head_commit")
        or report.get("head_sha")
        or report.get("head")
    )

    # 3. Extract changed files
    raw_changes = (
        report.get("changed_files")
        or report.get("changes")
        or report.get("files")
        or report.get("file_changes")
        or []
    )

    normalized = []

    # 4. Normalize every changed file
    for item in raw_changes:

        if isinstance(item, str):
            path = item
            status = "modified"
            old_path = None
            new_path = None

        elif isinstance(item, dict):
            path = (
                item.get("file")
                or item.get("path")
                or item.get("filename")
                or item.get("new_path")
                or item.get("old_path")
            )

            status = (
                item.get("status")
                or item.get("change_type")
                or item.get("type")
                or "modified"
            ).lower()

            old_path = item.get("old_path")
            new_path = item.get("new_path")

        else:
            continue

        if not path:
            continue

        # 5. Normalize Git status names
        if status in {"m", "change", "changed"}:
            status = "modified"

        elif status in {"a", "add", "added"}:
            status = "added"

        elif status in {"d", "delete", "deleted", "removed"}:
            status = "deleted"

        elif status in {"r", "rename", "renamed"}:
            status = "renamed"

        # 6. Store normalized file information
        normalized.append({
            "path": path,
            "status": status,
            "old_path": old_path,
            "new_path": new_path,
        })

    # 7. Validate report
    if not base_commit or not head_commit:
        raise ValueError(
            "Phase 1 report is missing Base or Head commit ID."
        )

    if not normalized:
        raise ValueError(
            "No file changes were found in the Phase 1 report."
        )

    return base_commit, head_commit, normalized
