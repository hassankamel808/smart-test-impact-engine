"""Build the M4 -> Stage D handoff: fix/parent SHAs and per-revision baseline selections.

Usage: python build_stage_d_handoff.py PATH_TO_BLACK_CLONE [--revision-data DIR]
       [--fix-id ID --base SHA --head SHA --out DIR]

Without the second line it rebuilds the five Stage D fixes. With it, it builds the same files for
one supplied pair (used by revision-pipeline/run_revision.py) and never falls back to old evidence.

For a fix whose parent-revision snapshot exists in --revision-data (written by
revision-pipeline/run_revisions.sh), the path and Coverage.py selections use that snapshot's
mapping and the head revision's own inventory, and the testmon selection is read from the
pair's testmon run. Fixes without revision data fall back to the canonical snapshot at
0aa7ce69 and its 796-node inventory, and are a qualified pilot: see stage-d-handoff/README.md.
"""

import argparse
import csv
import json
import re
import subprocess
from pathlib import Path

from mapping import fallback_set, footprints, load_mapping as load_mapping_csv

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage-d-handoff"
SNAPSHOT = ROOT / "canonical-coverage-snapshot"
MAPPING = ROOT / "canonical-mapping-status.csv"
REVISION_DATA = ROOT / "revision-data"
SCOPE = ("src", "action/main.py")  # Black's; other projects record theirs in the snapshot manifest

# (fix_id, upstream PR, fix/head SHA). Parents are read from git, not hard-coded.
FIXES = (
    ("fix-5687", 5687, "0aa7ce6926f097d06e348edf89937d3f770b37f1"),
    ("fix-5619", 5619, "e6928088181fb55872fa9013383a4834002c20bf"),
    ("fix-5666", 5666, "4799e3405c070545855722647cbc965eb527b41e"),
    ("fix-5683", 5683, "cf3e0938971fc5cd0d71e7b696e86a6fb953332a"),
    ("fix-5686", 5686, "0b5c7a41467e4090a366afc4c2bae701e6ede31e"),
)


def git(clone, *args):
    return subprocess.run(["git", "-C", str(clone), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def add_pair_arguments(parser):
    group = parser.add_argument_group("one supplied pair (all four are required together)")
    group.add_argument("--fix-id", help="output name, fix-<digits>")
    group.add_argument("--base", help="full base SHA")
    group.add_argument("--head", help="full head SHA")
    group.add_argument("--out", type=Path, help="output directory; must not be a historical one")


def requested_pair(parser, args, historical_out):
    """The supplied (fix_id, base, head), or None for the historical fixes."""
    values = (args.fix_id, args.base, args.head, args.out)
    if not any(values):
        return None
    if not all(values):
        parser.error("--fix-id, --base, --head and --out must be given together")
    if not re.fullmatch(r"fix-[0-9]+", args.fix_id):
        parser.error("--fix-id must look like fix-1234")
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (args.base, args.head)):
        parser.error("--base and --head must be full 40-character SHAs")
    if args.base == args.head:
        parser.error("--base and --head are the same commit")
    if args.out.resolve() == Path(historical_out).resolve():
        parser.error(f"refusing to overwrite the historical evidence in {historical_out}")
    return args.fix_id, args.base, args.head


def require_pair_evidence(data, fix_id, base, head):
    """A supplied pair needs its own complete evidence; there is no fallback to another revision."""
    needed = [data / "snapshots" / base / "manifest.json", data / "snapshots" / base / "mapping-status.csv",
              data / "inventories" / f"{base}.txt", data / "inventories" / f"{head}.txt",
              *(data / "testmon" / fix_id / "head" / name for name in ("run.json", "selected-ids.txt")),
              data / "testmon" / fix_id / "testmon-version.txt"]
    missing = [str(path) for path in needed if not path.is_file()]
    if missing:
        raise SystemExit("Incomplete evidence, nothing written. Missing:\n  " + "\n  ".join(missing))
    commit = json.loads(needed[0].read_text(encoding="utf-8"))["commit_sha"]
    if commit != base:
        raise SystemExit(f"Snapshot belongs to {commit}, not to the supplied base {base}")


def repository_path(path):
    path = Path(path).resolve()
    return path.relative_to(ROOT.parent.parent).as_posix() if path.is_relative_to(ROOT.parent.parent) else str(path)


def pull_request(subject):
    """The PR number that ends a squash-merge subject, e.g. 'Fix x (#123)', or an empty string."""
    match = re.search(r"\(#(\d+)\)\s*$", subject)
    return int(match.group(1)) if match else ""


def in_scope(path, scope=SCOPE):
    """Production Python code: a scope entry is a directory or one file."""
    return path.endswith(".py") and any(path == entry or path.startswith(entry + "/") for entry in scope)


def coverage_source(scope):
    """Coverage.py takes directories only, so a single-file module needs the whole tree (filtered on export)."""
    return ["."] if any(entry.endswith(".py") for entry in scope) else list(scope)


def load_mapping(path=MAPPING):
    return load_mapping_csv(path)


def read_ids(path):
    return sorted(line for line in Path(path).read_text(encoding="utf-8").splitlines() if line)


def path_selection(production, inventory):
    """Frozen rule: tests/test_<stem>.py; full suite if any changed file lacks a module."""
    if not production:
        return set(inventory), "empty change list: full suite"
    modules = {node.split("::", 1)[0] for node in inventory}
    selected = set()
    for path in production:
        module = f"tests/test_{Path(path).stem}.py"
        if module not in modules:
            return set(inventory), f"no collected {module}: full suite"
        selected |= {node for node in inventory if node.startswith(module + "::")}
    return selected, "matching test module"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("black_clone", type=Path)
    parser.add_argument("--revision-data", type=Path, default=REVISION_DATA)
    add_pair_arguments(parser)
    args = parser.parse_args()
    data = args.revision_data
    pair = requested_pair(parser, args, OUT)
    out, snapshot_dir, mapping_path = OUT, SNAPSHOT, MAPPING
    if pair:
        require_pair_evidence(data, *pair)
        out = args.out
        snapshot_dir = data / "snapshots" / pair[1]
        mapping_path = snapshot_dir / "mapping-status.csv"

    manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
    canonical_commit = manifest["commit_sha"]
    scope = manifest["configuration"]["production_scope"]
    is_black = manifest["repository"] == "psf/black"
    snapshot_date = git(args.black_clone, "show", "-s", "--format=%cI", canonical_commit)
    canonical_id, canonical_mapping = load_mapping(mapping_path)
    out.mkdir(parents=True, exist_ok=True)

    fix_rows, path_rows, cov_rows, testmon_rows, summary = [], [], [], [], []
    for fix_id, pr, head in ([(pair[0], None, pair[2])] if pair else FIXES):
        if pair:
            base = pair[1]
        else:
            parents = git(args.black_clone, "show", "-s", "--format=%P", head).split()
            assert len(parents) == 1, f"{head} is a merge commit"
            base = parents[0]
        subject = git(args.black_clone, "show", "-s", "--format=%s", head)
        pr = pull_request(subject) if pair else pr
        head_date = git(args.black_clone, "show", "-s", "--format=%cI", head)
        base_date = git(args.black_clone, "show", "-s", "--format=%cI", base)
        changed = git(args.black_clone, "diff", "--name-only", base, head).splitlines()
        production = sorted(p for p in changed if in_scope(p, scope))
        tests = sorted(p for p in changed if p.startswith("tests/"))
        other = sorted(set(changed) - set(production) - set(tests))
        fix_rows.append([fix_id, pr, subject, base, head, base_date, head_date,
                         "|".join(production), "|".join(tests), "|".join(other)])

        parent_mapping = data / "snapshots" / base / "mapping-status.csv"
        if parent_mapping.exists():
            snapshot_id, mapping = load_mapping(parent_mapping)
            snapshot_commit = json.loads((parent_mapping.parent / "manifest.json").read_text(encoding="utf-8"))["commit_sha"]
        else:
            snapshot_id, mapping = canonical_id, canonical_mapping
            snapshot_commit = canonical_commit
        head_inventory = data / "inventories" / f"{head}.txt"
        inventory = read_ids(head_inventory) if head_inventory.exists() else sorted(r["test_id"] for r in mapping)
        footprint = footprints(mapping)
        fallback = {t: r for t, r in fallback_set(mapping).items() if t in set(inventory)}

        # Snapshot commit relative to the base: same, ancestor (older), or later (future data).
        if snapshot_commit == base:
            relation = "parent revision"
        elif subprocess.run(["git", "-C", str(args.black_clone), "merge-base", "--is-ancestor",
                             snapshot_commit, base]).returncode == 0:
            relation = "older than parent"
        else:
            relation = "later than parent (future data)"

        keys = [base, head, fix_id, snapshot_id, snapshot_commit]
        selected, reason = path_selection(production, inventory)
        path_rows += [[*keys, "path", node, reason] for node in sorted(selected)]
        summary.append([*keys, relation, "path", len(inventory), len(selected), reason])

        direct = {node for node in inventory if footprint.get(node, set()) & set(production)}
        for selector, ids in (("coverage-only", direct), ("coverage-conservative", direct | set(fallback))):
            for node in sorted(ids):
                why = "direct file hit" if node in direct else f"mandatory fallback: {fallback[node]}"
                cov_rows.append([*keys, selector, node, why])
            summary.append([*keys, relation, selector, len(inventory), len(ids), ""])
        testmon_dir = data / "testmon" / fix_id
        if (testmon_dir / "head" / "run.json").exists():
            run = json.loads((testmon_dir / "head" / "run.json").read_text(encoding="utf-8"))
            selected = read_ids(testmon_dir / "head" / "selected-ids.txt")
            version = (testmon_dir / "testmon-version.txt").read_text(encoding="utf-8").strip()
            testmon_rows += [[*keys, "testmon", node, f"testmon {version}, state from a fresh full run at base"]
                             for node in selected]
            summary.append([*keys, relation, "testmon", len(inventory), len(selected),
                            f"pytest-testmon {version}; head exit {run['exit_status']}; {run['wall_seconds']:.1f} s"])
        else:
            summary.append([*keys, relation, "testmon", len(inventory), "", "not run: needs Docker"])

    selection_header = ["base_sha", "head_sha", "fix_id", "snapshot_id", "snapshot_commit",
                        "selector", "test_id", "reason"]
    for name, header, rows in (
        ("fix_shas.csv", ["fix_id", "upstream_pr", "subject", "parent_sha", "fix_sha", "parent_date",
                          "fix_date", "production_files", "test_files", "other_files"], fix_rows),
        ("selected-tests-path.csv", selection_header, path_rows),
        ("selected-tests-coveragepy.csv", selection_header, cov_rows),
        ("selected-tests-testmon.csv", selection_header, testmon_rows),
        ("selection-summary.csv", ["base_sha", "head_sha", "fix_id", "snapshot_id", "snapshot_commit",
                                   "snapshot_vs_parent", "selector", "inventory_count", "selected_count",
                                   "note"], summary),
    ):
        with (out / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)

    config = manifest["configuration"]
    provenance = {
        "snapshot_id": canonical_id,
        "repository": manifest.get("repository", "psf/black"),
        "commit_sha": canonical_commit,
        "commit_date": snapshot_date,
        "collected_at": manifest["collected_at"],
        "image": manifest["environment"]["docker"]["image"] if pair else "black-ref:0aa7ce6",
        "image_id": manifest["environment"]["docker"]["digest"],
        "environment": {k: manifest["environment"][k] for k in
                        ("os", "architecture", "python_version", "pytest_version", "coverage_version")},
        "pytest_cov": None,
        "scope": {
            "method": "Coverage.py API inside a pytest plugin (no pytest-cov, so neither --cov=black nor --cov=src)",
            "coverage_source_option": ["src", "action"] if is_black else coverage_source(scope),
            "approved_scope_after_filter": list(config["production_scope"]),
            "equivalent_cli": "closest to --cov=src plus action/main.py; wider than --cov=black "
                              "(adds src/blackd, src/blib2to3, action/main.py)" if is_black
                              else "closest to " + " ".join(f"--cov={entry}" for entry in coverage_source(scope)),
            "coverage_engine": config["coverage_engine"],
        },
        "commands": {
            "host": (f"python experiments/m4/revision-pipeline/run_revision.py --repo {'BLACK_CLONE' if is_black else 'CLONE'} "
                     f"--base {pair[1]} --commit {pair[2]}" if pair
                     else "bash experiments/m4/run_snapshot.sh OUTPUT_DIR"),
            "collection": config["collection_command"],
            "coverage": config["coverage_command"],
        },
        "environment_variables": config["environment_variables"],
        "optional_dependencies": config["optional_dependencies"],
        "inventory_size": len(canonical_mapping),
        "revision_snapshots": "per-fix parent snapshots, when present, are listed in selection-summary.csv "
                              f"and {repository_path(data / 'images.csv')}",
        "manifest": repository_path(snapshot_dir / "manifest.json"),
        "environment_manifest": "experiments/m4/canonical-environment-manifest.json" if is_black
                                else repository_path(snapshot_dir / "manifest.json"),
    }
    (out / "snapshot-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    for row in summary:
        print(row[2], row[5], row[6], row[8], row[9])


if __name__ == "__main__":
    main()
