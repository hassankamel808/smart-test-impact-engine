"""Function-level dynamic test selection for the M3 Hybrid integration.

Usage: python dynamic_selection.py PATH_TO_BLACK_CLONE

For each fix in build_stage_d_handoff.FIXES:
1. Changed lines (git diff -U0 base..head) are mapped to their innermost enclosing
   function: removed lines via the base AST, added lines via the head AST.
2. Each changed function is located by qualified name in the snapshot revision's AST.
3. A test is selected when its recorded per-test lines hit that function's body.
Changes outside any function (module or class body), and functions missing from the
snapshot revision, fall back to file-level coverage of that file. Tests without a
trusted footprint are always included. Output follows the agreed Hybrid JSON format.
"""

import argparse
import ast
import csv
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

from build_stage_d_handoff import FIXES, in_scope

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / "canonical-coverage-snapshot"
OUT = ROOT / "dynamic-selection"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


def function_spans(source):
    """Return [(qualname, body_start, end)] for every def; body excludes def/decorator lines."""
    spans = []

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}"
                if not isinstance(child, ast.ClassDef):
                    spans.append((name, child.body[0].lineno, child.end_lineno))
                visit(child, name + ".")
            else:
                visit(child, prefix)

    visit(ast.parse(source), "")
    return spans


def innermost(spans, line):
    hits = [s for s in spans if s[1] <= line <= s[2]]
    return min(hits, key=lambda s: s[2] - s[1])[0] if hits else None


def changed_lines(clone, base, head, path):
    old, new = [], []
    for row in git(clone, "diff", "-U0", base, head, "--", path).splitlines():
        match = HUNK.match(row)
        if match:
            a, b, c, d = match.groups()
            old += range(int(a), int(a) + (1 if b is None else int(b)))
            new += range(int(c), int(c) + (1 if d is None else int(d)))
    return old, new


def load_coverage():
    lines = defaultdict(lambda: defaultdict(set))  # file -> test -> lines
    with (SNAPSHOT / "per-test-line-coverage.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            lines[row["source_file"]][row["test_id"]].add(int(row["line_number"]))
    return lines


def describe(test_id, method, reason):
    test_file, _, rest = test_id.partition("::")
    return {"test_id": test_id, "test_name": rest.rsplit("::", 1)[-1], "test_file": test_file,
            "selection_method": method, "reason": reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("black_clone", type=Path)
    args = parser.parse_args()
    clone = args.black_clone

    manifest = json.loads((SNAPSHOT / "manifest.json").read_text(encoding="utf-8"))
    snapshot_commit = manifest["commit_sha"]
    with (ROOT / "canonical-mapping-status.csv").open(newline="", encoding="utf-8") as stream:
        mapping = list(csv.DictReader(stream))
    inventory = {row["test_id"] for row in mapping}
    untrusted = {row["test_id"] for row in mapping if row["fallback_reason"]}
    coverage = load_coverage()
    OUT.mkdir(exist_ok=True)

    summary = []
    for fix_id, _pr, head in FIXES:
        base = git(clone, "show", "-s", "--format=%P", head).split()[0]
        changed = git(clone, "diff", "--name-only", base, head).splitlines()
        selected = {}  # test_id -> reason (first, strongest reason wins)
        functions, file_fallback, notes = [], [], []

        for path in (p for p in changed if in_scope(p)):
            old, new = changed_lines(clone, base, head, path)
            base_spans = function_spans(git(clone, "show", f"{base}:{path}"))
            head_spans = function_spans(git(clone, "show", f"{head}:{path}"))
            names = {innermost(base_spans, n) for n in old} | {innermost(head_spans, n) for n in new}
            snap_spans = {name: (start, end) for name, start, end in
                          function_spans(git(clone, "show", f"{snapshot_commit}:{path}"))}
            widen = None in names
            for name in sorted(filter(None, names)):
                if name not in snap_spans:
                    widen = True
                    notes.append(f"{path}:{name} absent from snapshot revision")
                    continue
                start, end = snap_spans[name]
                functions.append(f"{path}:{name}")
                for test, hit in coverage[path].items():
                    if any(start <= n <= end for n in hit):
                        selected.setdefault(test, "COVERED_CHANGED_CODE")
            if widen:
                file_fallback.append(path)
                for test in coverage[path]:
                    selected.setdefault(test, "COVERED_CHANGED_FILE")

        for test in untrusted:
            selected.setdefault(test, "NO_TRUSTED_FOOTPRINT")

        new_tests = [p for p in changed if p.startswith("tests/")]
        partial = []
        if snapshot_commit != base:
            partial.append(f"footprints from snapshot {snapshot_commit[:8]}, not base revision")
        if new_tests:
            partial.append("changed test files may add tests absent from the snapshot inventory: "
                           + ", ".join(new_tests))
        partial += notes
        fallback = []
        if file_fallback:
            fallback.append("change outside a mapped function, file-level coverage used for: "
                            + ", ".join(file_fallback))
        fallback.append(f"{len(untrusted)} tests without trusted footprint included")

        result = {
            "base_commit": base,
            "head_commit": head,
            "changed_files_count": len(changed),
            "changed_files": changed,
            "total_tests": len(inventory),
            "selected_tests_count": len(selected),
            "selected_tests": [describe(t, "COVERAGE", selected[t]) for t in sorted(selected)],
            "selection_status": "partial" if partial else "complete",
            "fallback": True,
            "fallback_reason": "; ".join(fallback + partial),
        }
        (OUT / f"{fix_id}.json").write_text(json.dumps(result, indent=4) + "\n", encoding="utf-8")
        counts = defaultdict(int)
        for reason in selected.values():
            counts[reason] += 1
        summary.append([fix_id, base, head, len(inventory), len(selected), counts["COVERED_CHANGED_CODE"],
                        counts["COVERED_CHANGED_FILE"], counts["NO_TRUSTED_FOOTPRINT"],
                        result["selection_status"], "|".join(functions), "|".join(file_fallback)])

    with (OUT / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["fix_id", "base_commit", "head_commit", "total_tests", "selected", "covered_changed_code",
                         "covered_changed_file", "no_trusted_footprint", "selection_status",
                         "changed_functions", "file_level_fallback"])
        writer.writerows(summary)
        for row in summary:
            print(*row[:9], row[10] or "-")


if __name__ == "__main__":
    main()
