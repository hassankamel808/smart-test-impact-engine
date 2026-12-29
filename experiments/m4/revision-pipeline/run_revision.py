#!/usr/bin/env python3
"""Run the M4 revision pipeline for any base/head pair of a Python project tested with pytest.

  python run_revision.py --repo /path/to/clone --base BASE_COMMIT --commit HEAD_COMMIT
                         [--base-inventory FILE] [--head-inventory FILE] [--output-root DIR]

Writes experiments/m4/pairs/<project>/<base 12>-<head 12>/ with the same three folders, files and
formats as the five historical fixes: revision-data/, dynamic-selection/ and stage-d-handoff/.
Needs Docker on Linux. The repository is only read: both commits are exported with git archive.

Black uses M2's pinned image. Any other project gets an environment image built from the same pinned
Python and the head revision's own test dependencies. It must have its tests in tests/, use pytest,
and pass them at the base commit. Building runs the project's code with network access, so use only
repositories you trust.

Evidence is collected in <output root>/.incomplete/ and moved into place only when it is complete.
revision-data/SHA256SUMS is written last, after validation: a pair without it is unfinished.

--base-inventory / --head-inventory: pytest node IDs, one per line, expected at that commit. They
are checked against the inventories the pipeline collects itself; any difference stops the run.

Exit codes: 64 usage, 65 invalid input or incomplete evidence, 69 missing tool, 74 output already
exists, 75 validation failed. Codes 70-73, 77 and 78 come from the shell scripts (see README.md).
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
M4 = HERE.parent
REPO = M4.parent.parent
sys.path.insert(0, str(M4))

from build_stage_d_handoff import pull_request  # noqa: E402

SCHEMAS = ("dynamic-selection.schema.json", "dynamic-selection-provenance.schema.json")
# Top-level folders and files that are not the product. A change to any of them selects the full suite.
NOT_PRODUCTION = {"tests", "test", "testing", "docs", "doc", "examples", "example", "benchmarks", "benchmark",
                  "scripts", "tools", "ci"}
TOOL_MODULES = {"setup.py", "conftest.py", "noxfile.py", "tasks.py", "fabfile.py", "dodo.py"}
# The project's addopts are dropped: options such as --cov, -n or -k would change what is measured.
PROJECT_PYTEST_ARGS = "-p no:randomly -o addopts= tests"


class PipelineError(Exception):
    def __init__(self, message, code=65):
        super().__init__(message)
        self.code = code


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8")


def resolve_commit(repo, value, side):
    """Full SHA of a commit given as 7-40 hex characters."""
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", value):
        raise PipelineError(f"{side}: '{value}' is not a commit SHA (7 to 40 hexadecimal characters)")
    result = git(repo, "rev-parse", "--verify", "--quiet", f"{value}^{{commit}}")
    if result.returncode:
        raise PipelineError(f"{side}: {value} is not a commit in {repo}, or is ambiguous. Fetch it first if it is new.")
    return result.stdout.strip()


def is_black(repo, sha):
    pyproject = git(repo, "show", f"{sha}:pyproject.toml")
    project = re.search(r"^\[project\]$(.*?)(?=^\[|\Z)", pyproject.stdout, re.M | re.S)
    return bool(not pyproject.returncode and project
                and re.search(r"^name\s*=\s*[\"']black[\"']", project.group(1), re.M))


def repository_name(repo):
    """owner/name from the origin remote, else local/<folder>; lowercase, as the snapshot schema requires."""
    url = git(repo, "remote", "get-url", "origin").stdout.strip().rstrip("/").removesuffix(".git")
    remote = re.search(r"^(?:https?://|ssh://|git@)[^/:]+(?::\d+/|[:/])(?:.+/)?([^/]+)/([^/]+)$", url)
    parts = remote.groups() if remote else ("local", repo.name)
    return "/".join(re.sub(r"[^a-z0-9_.-]+", "-", part.lower()).lstrip("_.-") or "project" for part in parts)


def production_scope(paths):
    """Directories and modules that hold production code: src/, else top-level packages and modules."""
    if any(path.startswith("src/") and path.endswith(".py") for path in paths):
        return ["src"]
    packages = {path.split("/")[0] for path in paths if re.fullmatch(r"[^/]+/__init__\.py", path)}
    modules = {path for path in paths if "/" not in path and path.endswith(".py")}
    return sorted((packages - NOT_PRODUCTION) | (modules - TOOL_MODULES))


def project_settings(repo, base, head):
    """Environment variables that tell the shell scripts how to handle a project other than Black."""
    trees = {sha: git(repo, "ls-tree", "-r", "--name-only", "-z", sha).stdout.split("\0") for sha in (base, head)}
    for sha, paths in trees.items():
        if not {"pyproject.toml", "setup.py", "setup.cfg"} & set(paths):
            raise PipelineError(f"{sha[:12]} is not an installable Python project "
                                "(no pyproject.toml, setup.py or setup.cfg at the top level)")
        if not any(re.fullmatch(r"tests/(.+/)?(test_[^/]*|[^/]*_test)\.py", path) for path in paths):
            raise PipelineError(f"{sha[:12]} has no test modules in a top-level tests/ folder")
        if git(repo, "grep", "-qwF", "-e", "pytest", sha, "--",
               "*.toml", "*.cfg", "*.ini", "*.txt", "*.in", "setup.py", "tests/*.py").returncode:
            raise PipelineError(f"{sha[:12]} does not mention pytest in its configuration or tests")
    scope = production_scope(trees[base])
    if not scope:
        raise PipelineError(f"{base[:12]} has no Python package in src/ or at the top level")
    if not all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", entry) for entry in scope):
        raise PipelineError(f"unsupported characters in source folder names: {', '.join(scope)}")
    name = repository_name(repo)
    slug = re.sub(r"[^a-z0-9]+", "-", name).strip("-")
    return {"M4_PROJECT": name, "M4_SCOPE": ":".join(scope), "M4_IMAGE_REPO": f"m4-{slug}-{head[:12]}",
            "M4_PYTEST_ARGS": PROJECT_PYTEST_ARGS}


def fix_id_for(repo, base, head):
    """fix-<PR> when base is head's only parent, as for the historical fixes; else a number from both SHAs."""
    parents = git(repo, "show", "-s", "--format=%P", head).stdout.split()
    number = pull_request(git(repo, "show", "-s", "--format=%s", head).stdout.strip())
    if parents == [base] and number:
        return f"fix-{number}"
    return f"fix-{int(hashlib.sha256((base + head).encode()).hexdigest()[:12], 16)}"


def check_inventory_file(path, side):
    ids = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not ids or len(ids) != len(set(ids)) or not all("::" in test for test in ids):
        raise PipelineError(f"{side} inventory {path} must list unique pytest node IDs, one per line")


def run(command, log=None, code=None, **options):
    """Stream a command's output; append it to log when given. Waits until the output is closed."""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", **options) as process:
        handle = log.open("a", encoding="utf-8", newline="\n") if log else None
        for line in process.stdout:
            print(line, end="", flush=True)
            if handle:
                handle.write(line)
        if handle:
            handle.close()
    if process.returncode:
        raise PipelineError(f"{Path(str(command[1])).name} failed with exit code {process.returncode}",
                            code or process.returncode)


def write_checksums(data):
    rows = []
    for path in sorted(p for p in data.rglob("*") if p.is_file() and p.name != "SHA256SUMS"):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        rows.append(f"{digest.hexdigest()}  ./{path.relative_to(data).as_posix()}\n")
    with (data / "SHA256SUMS").open("w", encoding="utf-8", newline="\n") as handle:
        handle.writelines(rows)


def generate(repo, pair_dir, fix_id, base, head):
    """Selections, handoff files and validation from collected evidence."""
    data, selection = pair_dir / "revision-data", pair_dir / "dynamic-selection"
    log = data / "logs" / "pipeline.log"
    pair = ["--revision-data", str(data), "--fix-id", fix_id, "--base", base, "--head", head, "--out"]
    run([sys.executable, str(M4 / "dynamic_selection.py"), str(repo), *pair, str(selection)], log, 65)
    run([sys.executable, str(M4 / "build_stage_d_handoff.py"), str(repo), *pair,
         str(pair_dir / "stage-d-handoff")], log, 65)
    for name in SCHEMAS:
        shutil.copyfile(M4 / "dynamic-selection" / name, selection / name)
    run([sys.executable, str(M4 / "validate_dynamic_selection.py"), str(selection)], log, 75)
    write_checksums(data)


def publish(repo, staging, final, fix_id, base, head):
    """Move complete evidence into place and generate from there; undo the move on any failure.

    Provenance records repository-relative paths, so generation must run at the final location.
    """
    final.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(final)
    try:
        generate(repo, final, fix_id, base, head)
    except BaseException:
        final.rename(staging)
        raise


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, required=True, help="local Git clone of the project")
    parser.add_argument("--base", required=True, help="base commit SHA")
    parser.add_argument("--commit", "--head", dest="head", required=True, help="head commit SHA")
    parser.add_argument("--base-inventory", type=Path, help="expected pytest inventory at the base commit")
    parser.add_argument("--head-inventory", type=Path, help="expected pytest inventory at the head commit")
    parser.add_argument("--output-root", type=Path, default=M4 / "pairs",
                        help="default: experiments/m4/pairs; must be inside this repository")
    return parser.parse_args(argv)


def execute(args):
    repo = args.repo.resolve()
    if not repo.is_dir() or git(repo, "rev-parse", "--git-dir").returncode:
        raise PipelineError(f"{args.repo} is not a readable Git repository")
    base, head = (resolve_commit(repo, value, side) for value, side in ((args.base, "--base"), (args.head, "--commit")))
    if base == head:
        raise PipelineError(f"--base and --commit are the same commit ({base}); there is no change to select tests for")
    project = {} if is_black(repo, base) and is_black(repo, head) else project_settings(repo, base, head)
    for path, side in ((args.base_inventory, "base"), (args.head_inventory, "head")):
        if path:
            if not path.is_file():
                raise PipelineError(f"{side} inventory not found: {path}")
            check_inventory_file(path, side)

    root = args.output_root.resolve()
    if not root.is_relative_to(REPO):
        raise PipelineError(f"--output-root must be inside {REPO}: provenance records repository-relative paths", 64)
    if any(root.is_relative_to(M4 / name) for name in ("revision-data", "dynamic-selection", "stage-d-handoff")):
        raise PipelineError("--output-root must not be a historical evidence folder", 64)
    name = f"{base[:12]}-{head[:12]}"
    final, staging = root / project.get("M4_PROJECT", "black").split("/")[-1] / name, root / ".incomplete" / name
    if final.exists():
        raise PipelineError(f"{final} already exists. Remove it or choose another --output-root.", 74)
    for tool in ("docker", "bash"):
        if not shutil.which(tool):
            raise PipelineError(f"{tool} is required; run this in Linux (on Windows: inside WSL)", 69)

    fix_id = fix_id_for(repo, base, head)
    print(f"{fix_id}: base {base}, head {head}", flush=True)
    if project:
        print(f"project {project['M4_PROJECT']}, production code: {project['M4_SCOPE'].replace(':', ', ')}", flush=True)
    if git(repo, "merge-base", "--is-ancestor", base, head).returncode:
        print("note: base is not an ancestor of head; the difference between the two trees is used", flush=True)
    if staging.exists():  # left by a failed run of this same pair; evidence is always collected afresh
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    inherited = {key: value for key, value in os.environ.items()
                 if key not in ("M4_PROJECT", "M4_SCOPE", "M4_IMAGE_REPO", "M4_PYTEST_ARGS")}
    environment = {**inherited, **project, "BLACK_CLONE": str(repo), "M4_REVISION_DATA": str(staging / "revision-data")}
    for path, key in ((args.base_inventory, "M4_BASE_INVENTORY"), (args.head_inventory, "M4_HEAD_INVENTORY")):
        environment[key] = str(path.resolve()) if path else ""
    try:
        run(["bash", str(HERE / "run_revisions.sh"), "--collect-pair", fix_id, base, head], env=environment)
        run(["bash", str(HERE / "run_head_full_suite.sh"), "--pair", fix_id, head], env=environment)
        publish(repo, staging, final, fix_id, base, head)
    except PipelineError as error:
        raise PipelineError(f"{error}\nNothing was published. Partial evidence and logs: {staging}", error.code) from error
    print(f"complete: {final}")
    return final


def main(argv=None):
    args = parse_args(argv)
    try:
        execute(args)
    except PipelineError as error:
        print(f"error: {error}", file=sys.stderr)
        return error.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
