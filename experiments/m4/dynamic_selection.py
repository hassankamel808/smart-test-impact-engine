"""Function-level dynamic test selection for the M3 Hybrid integration.

Usage: python dynamic_selection.py PATH_TO_BLACK_CLONE [--revision-data DIR]

For each fix in build_stage_d_handoff.FIXES this writes three files to dynamic-selection/:
- <fix>.json             the agreed Hybrid input (unchanged field set)
- <fix>.trace.json       per selected test: why it was selected, with the matching function,
                         changed lines and intersecting covered lines
- <fix>.provenance.json  snapshot and inventory identity, change handling, structured
                         fallback and partial-status reasons

Coverage comes from the parent-revision snapshot in --revision-data when one exists, otherwise
from the canonical snapshot (then the result is marked partial). Rules are documented in
dynamic-selection/README.md.
"""

import argparse
import ast
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from build_stage_d_handoff import FIXES, in_scope
from mapping import fallback_set, load_mapping, mapping_rows
from validate_snapshot import snapshot_id

ROOT = Path(__file__).resolve().parent
CANONICAL = ROOT / "canonical-coverage-snapshot"
CANONICAL_MAPPING = ROOT / "canonical-mapping-status.csv"
REVISION_DATA = ROOT / "revision-data"
OUT = ROOT / "dynamic-selection"
GENERATOR = "m4-dynamic-selection/4"
CACHE_DECORATORS = {"lru_cache", "cache", "cached_property"}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

# Reason codes, strongest first. A test keeps the first reason it receives; all evidence is kept.
COVERED_CHANGED_CODE = "COVERED_CHANGED_CODE"
COVERED_CHANGED_FILE = "COVERED_CHANGED_FILE"
CHANGED_TEST_FILE = "CHANGED_TEST_FILE"
CHANGED_TEST_DATA = "CHANGED_TEST_DATA"
NEW_TEST_AT_HEAD = "NEW_TEST_AT_HEAD"
NO_TRUSTED_FOOTPRINT = "NO_TRUSTED_FOOTPRINT"
FULL_SUITE_FALLBACK = "FULL_SUITE_FALLBACK"


# Copied into every provenance file, so a consumer sees them without reading the report.
KNOWN_LIMITATIONS = [
    {"code": "CACHED_FUNCTIONS",
     "detail": "A cached function body is recorded only for the test that fills the cache. Changes to cached "
               "functions, or to production functions they call by name, select the full suite. Import aliases, "
               "callbacks and dynamic dispatch are not followed, so a relevant test can still be missed there; "
               "run the full suite where that risk applies."},
    {"code": "COVERAGE_ROW_VARIATION",
     "detail": "Recollecting the five parent snapshots on a second host changed about 0.09% of per-test coverage "
               "rows. The five dynamic selections were byte-identical; this says nothing about other selectors "
               "or other revisions."},
]


# ---------------------------------------------------------------- git helpers

def git(clone, *args, check=True):
    result = subprocess.run(["git", "-C", str(clone), *args], capture_output=True,
                            text=True, encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def show(clone, revision, path):
    """File content at revision, or None when the path does not exist there."""
    result = git(clone, "show", f"{revision}:{path}", check=False)
    return result.stdout if result.returncode == 0 else None


def name_status(clone, base, head):
    """[(status letter, old_path, new_path)] with rename detection."""
    fields = git(clone, "diff", "--name-status", "-M", "-z", base, head).stdout.split("\0")
    changes, index = [], 0
    while index < len(fields) and fields[index]:
        status = fields[index][0]
        if status in "RC":
            changes.append((status, fields[index + 1], fields[index + 2]))
            index += 3
        else:
            path = fields[index + 1]
            changes.append((status, None if status == "A" else path, None if status == "D" else path))
            index += 2
    return changes


def changed_lines(clone, base, base_path, head, head_path):
    """Changed line numbers on each side of one file pair (zero-context diff)."""
    old, new = [], []
    diff = git(clone, "diff", "-U0", f"{base}:{base_path}", f"{head}:{head_path}").stdout
    for row in diff.splitlines():
        match = HUNK.match(row)
        if match:
            a, b, c, d = match.groups()
            old += range(int(a), int(a) + (1 if b is None else int(b)))
            new += range(int(c), int(c) + (1 if d is None else int(d)))
    return old, new


def relation(clone, snapshot_commit, base):
    if snapshot_commit == base:
        return "base revision"
    if git(clone, "merge-base", "--is-ancestor", snapshot_commit, base, check=False).returncode == 0:
        return "older than base"
    return "later than base (future data)"


# ---------------------------------------------------------------- AST helpers

def function_spans(source):
    """[(qualname, body_start, end)] for every def; the body excludes decorator and def lines."""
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


def functions_in(source):
    """[(qualname, node, names a caller may use)] for every def; a class name also means its constructor."""
    functions = []

    def visit(node, prefix, owner):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.", child.name)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names = {child.name}
                if owner and child.name in {"__init__", "__new__", "__post_init__"}:
                    names.add(owner)
                functions.append((prefix + child.name, child, names))
                visit(child, f"{prefix}{child.name}.", None)
            else:
                visit(child, prefix, owner)

    visit(ast.parse(source), "", None)
    return functions


def cached_functions(sources):
    """{path: [(qualname, start, end)]}: cached functions and everything they call, over all given files.

    A cached body is recorded only for the test that fills the cache, so later tests that depend on
    it have no coverage of it or of what it calls. Calls are matched by name, transitively and across
    modules. That can only widen the result, but it does not follow import aliases, callbacks or other
    dynamic dispatch. Spans include the decorator and def lines.
    """
    def identifier(node):
        node = node.func if isinstance(node, ast.Call) else node
        return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)

    functions = []
    for path, source in sources.items():
        try:
            functions += [(path, *entry) for entry in functions_in(source)]
        except SyntaxError:
            continue  # a changed file that does not parse is handled by file-level coverage
    pending = [f for f in functions if CACHE_DECORATORS & {identifier(d) for d in f[2].decorator_list}]
    found = {}
    while pending:
        path, name, node, _ = pending.pop()
        if (path, name, node.lineno) in found:
            continue
        found[path, name, node.lineno] = (min([node.lineno, *(d.lineno for d in node.decorator_list)]), node.end_lineno)
        called = {identifier(n) for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute))}
        pending += [f for f in functions if f[3] & called]
    result = defaultdict(list)
    for (path, name, _), (start, end) in sorted(found.items()):
        result[path].append((name, start, end))
    return result


def production_sources(clone, revision):
    paths = git(clone, "ls-tree", "-r", "--name-only", "-z", revision, "--", "src", "action").stdout.split("\0")
    return {path: show(clone, revision, path) for path in paths if in_scope(path)}


# ---------------------------------------------------------------- inputs

def inventory_hash(ids):
    return hashlib.sha256(("\n".join(sorted(ids)) + "\n").encode("utf-8")).hexdigest()


def read_inventory(path):
    ids = [line for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line]
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate IDs in {path}")
    return set(ids)


@dataclass
class Snapshot:
    commit: str
    snapshot_id: str
    inventory: set
    coverage: dict          # source file -> test -> set(lines)
    fallback: dict          # test -> reason
    image_digest: str = ""
    scope: list = field(default_factory=list)
    manifest_path: str = ""


def load_snapshot(directory, mapping_csv=None):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    identifier = snapshot_id(manifest)
    if mapping_csv and Path(mapping_csv).exists():
        mapped_id, rows = load_mapping(mapping_csv)
        if mapped_id != identifier:
            raise ValueError(f"{mapping_csv} belongs to snapshot {mapped_id}, not {identifier}")
    else:
        rows = mapping_rows(directory, manifest)
    coverage = defaultdict(lambda: defaultdict(set))
    with (directory / manifest["artifacts"]["per_test_mapping"]["path"]).open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            coverage[row["source_file"]][row["test_id"]].add(int(row["line_number"]))
    return Snapshot(
        commit=manifest["commit_sha"], snapshot_id=identifier,
        inventory={row["test_id"] for row in rows}, coverage=coverage, fallback=fallback_set(rows),
        image_digest=manifest["environment"]["docker"]["digest"],
        scope=manifest["configuration"]["production_scope"],
        manifest_path=str(directory.relative_to(ROOT.parent.parent)).replace("\\", "/")
        if directory.is_relative_to(ROOT.parent.parent) else str(directory),
    )


# ---------------------------------------------------------------- classification

def classify(path):
    pure = PurePosixPath(path)
    if in_scope(path):
        return "production"
    if path.startswith("tests/data/"):
        return "test-data"
    if path.startswith("tests/"):
        return "test-module" if pure.name.startswith("test_") and pure.suffix == ".py" else "test-support"
    if pure.suffix == ".md" or path.startswith(("docs/", ".github/")):
        return "ignored"
    return "other"


def parameter(test_id):
    """The bracketed pytest parameter of a node ID, or None."""
    match = re.search(r"\[(.*)\]$", test_id)
    return match.group(1) if match else None


# ---------------------------------------------------------------- selection

class Selection:
    def __init__(self, target):
        self.target = target
        self.reason = {}
        self.evidence = defaultdict(list)
        self.outside_target = set()

    def add(self, test, reason, evidence):
        if test not in self.target:
            self.outside_target.add(test)
            return
        self.reason.setdefault(test, reason)
        self.evidence[test].append({"reason": reason, **evidence})


def select(clone, base, head, snapshot, head_inventory=None, base_inventory=None):
    """Select tests for base..head. Returns (selection, details) without writing anything."""
    base_ids = base_inventory if base_inventory is not None else snapshot.inventory
    target = head_inventory if head_inventory is not None else snapshot.inventory
    selection = Selection(target)
    details = {"changes": [], "changed_functions": [], "file_level": [], "full_suite": [],
               "partial": [], "new_tests_at_head": [], "deleted_tests": [], "ignored_files": []}

    def full_suite(code, detail):
        details["full_suite"].append({"code": code, "detail": detail})

    def file_level(path, cause):
        details["file_level"].append({"file": path, "cause": cause})
        for test, hit in snapshot.coverage.get(path, {}).items():
            selection.add(test, COVERED_CHANGED_FILE,
                          {"file": path, "cause": cause, "covered_line_count": len(hit),
                           "snapshot_commit": snapshot.commit})

    cached_at = {}

    def cached(revision, path):
        if revision not in cached_at:
            cached_at[revision] = cached_functions(production_sources(clone, revision))
        return cached_at[revision][path]

    for status, old_path, new_path in name_status(clone, base, head):
        path = new_path or old_path
        category = classify(path)
        record = {"status": status, "old_path": old_path, "new_path": new_path, "category": category}
        details["changes"].append(record)

        if category == "production":
            if status in "AC":
                record["handling"] = "full suite: new source file has no coverage history"
                full_suite("ADDED_SOURCE_FILE", path)
                continue
            snap_path = old_path if show(clone, snapshot.commit, old_path) is not None else new_path
            snap_source = show(clone, snapshot.commit, snap_path) if snap_path else None
            if snap_source is None:
                record["handling"] = "full suite: file absent from snapshot revision"
                full_suite("SOURCE_FILE_NOT_IN_SNAPSHOT", path)
                continue
            if status == "D":
                record["handling"] = "file-level coverage of the deleted file"
                file_level(snap_path, "source file deleted")
                continue
            record["handling"] = "function-level" + (" via renamed path" if status == "R" else "")
            try:
                base_spans = function_spans(show(clone, base, old_path))
                head_spans = function_spans(show(clone, head, new_path))
                snap_spans = {name: (start, end) for name, start, end in function_spans(snap_source)}
            except SyntaxError as error:
                record["handling"] = "file-level: source does not parse"
                file_level(snap_path, f"syntax error: {error.msg}")
                continue
            old, new = changed_lines(clone, base, old_path, head, new_path)
            cached_changes = {name for revision, file, lines in ((base, old_path, old), (head, new_path, new))
                              for name, start, end in cached(revision, file)
                              if any(start <= line <= end for line in lines)}
            for name in sorted(cached_changes):
                full_suite("CACHED_FUNCTION_CHANGED", f"{path}:{name}")
            if cached_changes:
                record["handling"] += "; full suite: cached function changed"
            by_function = defaultdict(lambda: {"base_lines": [], "head_lines": []})
            for line in old:
                by_function[innermost(base_spans, line)]["base_lines"].append(line)
            for line in new:
                by_function[innermost(head_spans, line)]["head_lines"].append(line)
            causes = []
            if None in by_function:
                causes.append("change outside any function body (module, class, decorator or def line)")
            for name in sorted(filter(None, by_function)):
                if name not in snap_spans:
                    causes.append(f"function {name} absent from snapshot revision")
                    continue
                start, end = snap_spans[name]
                details["changed_functions"].append(
                    {"file": snap_path, "function": name, "snapshot_span": [start, end], **by_function[name]})
                for test, hit in snapshot.coverage.get(snap_path, {}).items():
                    lines = sorted(n for n in hit if start <= n <= end)
                    if lines:
                        selection.add(test, COVERED_CHANGED_CODE, {
                            "file": snap_path, "function": name, "snapshot_span": [start, end],
                            "changed_base_lines": by_function[name]["base_lines"],
                            "changed_head_lines": by_function[name]["head_lines"],
                            "covered_lines_in_function": lines, "snapshot_commit": snapshot.commit})
            for cause in causes:
                file_level(snap_path, cause)

        elif category == "test-module":
            if status == "D":
                record["handling"] = "test module deleted: its tests are not selectable at head"
                continue
            record["handling"] = "all tests in the changed module"
            for test in sorted(t for t in target if t.split("::", 1)[0] == new_path):
                selection.add(test, CHANGED_TEST_FILE, {"test_file": new_path, "change": status})

        elif category == "test-data":
            if status == "D":
                record["handling"] = "fixture deleted"
                continue
            stem = PurePosixPath(new_path).stem
            matches = sorted(t for t in target if parameter(t) == stem)
            if matches:
                record["handling"] = f"tests parametrised with '{stem}'"
                for test in matches:
                    selection.add(test, CHANGED_TEST_DATA, {"fixture": new_path, "change": status})
            elif head_inventory is not None:
                record["handling"] = "full suite: no test is parametrised with this fixture"
                full_suite("UNMATCHED_TEST_DATA", new_path)
            else:
                record["handling"] = "unresolved: needs the head inventory"
                details["partial"].append({"code": "UNRESOLVED_TEST_DATA", "detail": new_path})

        elif category == "test-support":
            record["handling"] = "full suite: shared test infrastructure changed"
            full_suite("TEST_SUPPORT_CHANGED", path)

        elif category == "ignored":
            record["handling"] = "ignored: documentation or CI metadata"
            details["ignored_files"].append(path)

        else:
            record["handling"] = "full suite: file outside the mapped scope"
            full_suite("UNMAPPED_FILE", path)

    if head_inventory is not None:
        details["new_tests_at_head"] = sorted(head_inventory - base_ids)
        details["deleted_tests"] = sorted(base_ids - head_inventory)
        for test in details["new_tests_at_head"]:
            selection.add(test, NEW_TEST_AT_HEAD, {"absent_from": "base inventory"})

    for test, reason in sorted(snapshot.fallback.items()):
        selection.add(test, NO_TRUSTED_FOOTPRINT, {"fallback_reason": reason})

    if snapshot.commit != base:
        details["partial"].insert(0, {"code": "SNAPSHOT_NOT_AT_BASE",
                                      "detail": f"footprints from {snapshot.commit}, base is {base}"})
    if head_inventory is None:
        details["partial"].append({"code": "HEAD_INVENTORY_UNAVAILABLE",
                                   "detail": "tests added or removed by the fix cannot be listed"})
    if details["partial"]:
        # Incomplete evidence must never produce a narrow selection that could be executed.
        full_suite("PARTIAL_EVIDENCE", ", ".join(p["code"] for p in details["partial"]))

    if details["full_suite"]:
        for test in sorted(target):
            selection.add(test, FULL_SUITE_FALLBACK, {"causes": [c["code"] for c in details["full_suite"]]})
    return selection, details


# ---------------------------------------------------------------- output

def describe(test_id, reason):
    test_file, _, rest = test_id.partition("::")
    return {"test_id": test_id, "test_name": rest.rsplit("::", 1)[-1], "test_file": test_file,
            "selection_method": "COVERAGE", "reason": reason}


def build_outputs(fix_id, base, head, changed_files, snapshot, selection, details, snapshot_relation,
                  head_inventory=None, base_inventory=None, inventory_paths=None):
    inventory_paths = inventory_paths or {}
    target = selection.target
    selected = sorted(selection.reason)
    counts = Counter(selection.reason.values())
    fallback_reasons = []
    if details["full_suite"]:
        fallback_reasons.append("full suite: " + ", ".join(f"{c['code']} ({c['detail']})" for c in details["full_suite"]))
    if details["file_level"]:
        fallback_reasons.append("file-level coverage used for: " + ", ".join(
            sorted({f"{item['file']} ({item['cause']})" for item in details["file_level"]})))
    fallback_reasons.append(f"{counts[NO_TRUSTED_FOOTPRINT]} tests without trusted footprint included")
    status = "partial" if details["partial"] else "complete"
    partial_text = [f"{p['code']}: {p['detail']}" for p in details["partial"]]

    result = {
        "base_commit": base,
        "head_commit": head,
        "changed_files_count": len(changed_files),
        "changed_files": changed_files,
        "total_tests": len(target),
        "selected_tests_count": len(selected),
        "selected_tests": [describe(t, selection.reason[t]) for t in selected],
        "selection_status": status,
        "fallback": True,
        "fallback_reason": "; ".join(fallback_reasons + partial_text),
    }

    def inventory_block(ids, path):
        return None if ids is None else {"path": path, "count": len(ids), "sha256": inventory_hash(ids)}

    provenance = {
        "generator": GENERATOR,
        "fix_id": fix_id,
        "base_commit": base,
        "head_commit": head,
        "selection_status": status,
        "snapshot": {
            "snapshot_id": snapshot.snapshot_id,
            "commit_sha": snapshot.commit,
            "relation_to_base": snapshot_relation,
            "docker_image_digest": snapshot.image_digest,
            "production_scope": snapshot.scope,
            "manifest": snapshot.manifest_path,
            "inventory": inventory_block(snapshot.inventory, snapshot.manifest_path),
        },
        "base_inventory": inventory_block(base_inventory, inventory_paths.get("base")),
        "head_inventory": inventory_block(head_inventory, inventory_paths.get("head")),
        "selection_inventory": inventory_block(target, inventory_paths.get("head") or snapshot.manifest_path),
        "changes": details["changes"],
        "changed_functions": details["changed_functions"],
        "file_level_fallback": details["file_level"],
        "full_suite_fallback": details["full_suite"],
        "mandatory_fallback": [{"test_id": t, "reason": r} for t, r in sorted(snapshot.fallback.items())],
        "partial_reasons": details["partial"],
        "known_limitations": KNOWN_LIMITATIONS,
        "new_tests_at_head": details["new_tests_at_head"],
        "deleted_tests": details["deleted_tests"],
        "not_selectable_at_head": sorted(selection.outside_target),
        "counts_by_reason": dict(sorted(counts.items())),
    }
    trace = {
        "fix_id": fix_id, "base_commit": base, "head_commit": head, "snapshot_id": snapshot.snapshot_id,
        "tests": {t: {"reason": selection.reason[t], "evidence": selection.evidence[t]} for t in selected},
    }
    return result, provenance, trace


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=4) + "\n", encoding="utf-8")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("black_clone", type=Path)
    parser.add_argument("--revision-data", type=Path, default=REVISION_DATA,
                        help="output of revision-pipeline/run_revisions.sh (parent snapshots and inventories); "
                             "keep it inside this repository, because provenance records repository-relative paths")
    args = parser.parse_args(argv)
    # Provenance paths are made relative to the repository root, which needs an absolute path here.
    args.revision_data = args.revision_data.resolve()
    return args


def main():
    args = parse_args()
    clone, data = args.black_clone, args.revision_data
    OUT.mkdir(exist_ok=True)

    canonical = None
    summary = []
    for fix_id, _pr, head in FIXES:
        base = git(clone, "show", "-s", "--format=%P", head).stdout.split()[0]
        parent_dir = data / "snapshots" / base
        if (parent_dir / "manifest.json").exists():
            snapshot = load_snapshot(parent_dir, parent_dir / "mapping-status.csv")
        else:
            canonical = canonical or load_snapshot(CANONICAL, CANONICAL_MAPPING)
            snapshot = canonical
        paths = {side: data / "inventories" / f"{sha}.txt" for side, sha in (("base", base), ("head", head))}
        inventories = {side: read_inventory(p) if p.exists() else None for side, p in paths.items()}
        rel_paths = {side: str(p.relative_to(ROOT.parent.parent)).replace("\\", "/")
                     for side, p in paths.items() if inventories[side] is not None and p.is_relative_to(ROOT.parent.parent)}

        selection, details = select(clone, base, head, snapshot, inventories["head"], inventories["base"])
        changed = git(clone, "diff", "--name-only", base, head).stdout.splitlines()
        result, provenance, trace = build_outputs(
            fix_id, base, head, changed, snapshot, selection, details, relation(clone, snapshot.commit, base),
            inventories["head"], inventories["base"], rel_paths)
        write_json(OUT / f"{fix_id}.json", result)
        write_json(OUT / f"{fix_id}.provenance.json", provenance)
        write_json(OUT / f"{fix_id}.trace.json", trace)

        counts = provenance["counts_by_reason"]
        summary.append([fix_id, base, head, snapshot.commit, provenance["snapshot"]["relation_to_base"],
                        result["total_tests"], result["selected_tests_count"],
                        *(counts.get(code, 0) for code in (
                            COVERED_CHANGED_CODE, COVERED_CHANGED_FILE, CHANGED_TEST_FILE, CHANGED_TEST_DATA,
                            NEW_TEST_AT_HEAD, NO_TRUSTED_FOOTPRINT, FULL_SUITE_FALLBACK)),
                        result["selection_status"],
                        "|".join(f"{f['file']}:{f['function']}" for f in details["changed_functions"]),
                        "|".join(sorted({f["file"] for f in details["file_level"]}))])

    with (OUT / "summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["fix_id", "base_commit", "head_commit", "snapshot_commit", "snapshot_vs_base",
                         "total_tests", "selected", "covered_changed_code", "covered_changed_file",
                         "changed_test_file", "changed_test_data", "new_test_at_head", "no_trusted_footprint",
                         "full_suite_fallback", "selection_status", "changed_functions", "file_level_fallback"])
        writer.writerows(summary)
    for row in summary:
        print(row[0], "selected", row[6], "of", row[5], row[14], "snapshot", row[3][:8], f"({row[4]})")


if __name__ == "__main__":
    main()
