"""Regression and adversarial tests for the M3 review items."""
import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from src import hybrid_selector as hybrid
from src.evaluate_selection import evaluate
from src.phase_one.change_detector import generate_report
from src.phase_three.dependency_analyzer import run_phase3
from src.phase_two.symbol_analyzer import run_phase2
from tests.schema_check import check
from tests.test_engine import BASE, HEAD, T1, experiment, git, graph, write

ROOT = Path(__file__).resolve().parent.parent
OTHER = "c" * 40


def schema(name):
    return json.loads((ROOT / "contracts" / name).read_text("utf-8"))


def ids_in(directory, name="selected_ids.txt"):
    path = directory / name
    return path.read_text("utf-8").splitlines() if path.is_file() else None


def edit(path, **changes):
    data = json.loads(path.read_text("utf-8"))
    data.update(changes)
    path.write_text(json.dumps(data), encoding="utf-8")


def run(tmp_path, arm, **options):
    return hybrid.run_hybrid(
        arm, tmp_path / "m4.json", tmp_path / "static.json", tmp_path / arm,
        tmp_path / "map.json", inventory_dir=tmp_path / "inv", **options)


# H1: nothing unsafe or empty is ever dispatched.

@pytest.mark.parametrize("m4_status,static", [
    ("partial", "missing"), ("partial", "partial"), ("complete", "missing"),
])
def test_arm_c_incomplete_evidence_broadens(tmp_path, m4_status, static):
    experiment(tmp_path, static_status="partial")
    edit(tmp_path / "m4.json", selection_status=m4_status)
    if static == "missing":
        (tmp_path / "static.json").unlink()
    result = run(tmp_path, "C")
    assert result["execution_safe"] is False
    assert result["execution"]["action"] == "DISPATCH_FULL_SUITE"
    assert len(ids_in(tmp_path / "C")) == 3
    check(result, schema("m3-selection.schema.json"))


def test_refuse_policy_writes_no_dispatch_list(tmp_path):
    experiment(tmp_path, static_status="partial")
    result = run(tmp_path, "C", incomplete_policy="refuse")
    assert result["status"] == "REFUSED"
    assert ids_in(tmp_path / "C") is None
    assert ids_in(tmp_path / "C", "candidate_ids.txt")
    check(result, schema("m3-selection.schema.json"))


@pytest.mark.parametrize("arm", ["C", "D"])
def test_mismatch_without_requested_head_is_refused(tmp_path, arm):
    experiment(tmp_path, static_head=OTHER)
    result = run(tmp_path, arm)
    assert result["status"] == "REFUSED"
    assert result["execution"]["reason_codes"] == ["COMMIT_MISMATCH"]
    assert ids_in(tmp_path / arm) is None


@pytest.mark.parametrize("arm", ["C", "D"])
def test_mismatch_with_requested_head_runs_its_full_suite(tmp_path, arm):
    experiment(tmp_path, static_head=OTHER)
    result = run(tmp_path, arm, head_commit=HEAD)
    assert result["execution"]["action"] == "DISPATCH_FULL_SUITE"
    assert len(ids_in(tmp_path / arm)) == 3


@pytest.mark.parametrize("arm", ["B", "D"])
def test_other_head_inventory_never_stands_in(tmp_path, arm):
    # Was: head "c...", tests of head "b...", execution_safe true.
    experiment(tmp_path)
    (tmp_path / "static.json").unlink()
    write(tmp_path / "inv", {f"{OTHER}.txt": "tests/t.py::test_other\n"})
    result = run(tmp_path, arm, head_commit=OTHER)
    assert [t["test_id"] for t in result["selected_tests"]] == [
        "tests/t.py::test_other"]
    assert result["execution_safe"] is False
    assert result["execution"]["action"] == "REFUSE"


def test_requested_base_mismatch_is_rejected(tmp_path):
    experiment(tmp_path)
    result = run(tmp_path, "B", base_commit=OTHER, head_commit=HEAD)
    assert result["evidence_valid"] is False
    assert result["execution"]["action"] == "DISPATCH_FULL_SUITE"


def test_static_evidence_from_another_inventory_is_rejected(tmp_path):
    experiment(tmp_path)
    edit(tmp_path / "static.json", inventory_sha256="0" * 64)
    result = run(tmp_path, "D")
    assert result["evidence_valid"] is False
    assert result["execution"]["action"] == "DISPATCH_FULL_SUITE"


@pytest.mark.parametrize("name", ["m4.json", "m4.provenance.json"])
def test_corrupt_evidence_in_arm_c(tmp_path, name):
    experiment(tmp_path)
    (tmp_path / name).write_text("{broken")
    result = run(tmp_path, "C", head_commit=HEAD)
    assert result["execution_safe"] is False
    # Without provenance the inventory cannot be verified, so it is refused.
    expected = "REFUSE" if "provenance" in name else "DISPATCH_FULL_SUITE"
    assert result["execution"]["action"] == expected


def test_refusal_removes_an_older_dispatch_list_and_exits_3(tmp_path):
    experiment(tmp_path, static_head=OTHER)
    write(tmp_path / "C", {"selected_ids.txt": "tests/t.py::stale\n"})
    process = subprocess.run(
        [sys.executable, "-B", "-m", "src.hybrid_selector", "--arm", "C",
         "--m4-file", str(tmp_path / "m4.json"),
         "--static-file", str(tmp_path / "static.json"),
         "--inventory-dir", str(tmp_path / "inv"),
         "--path-map-file", str(tmp_path / "map.json"),
         "--output-dir", str(tmp_path / "C")],
        cwd=ROOT, capture_output=True)
    assert process.returncode == 3
    assert ids_in(tmp_path / "C") is None


# H2: reconciliation.

def test_id_reconciliation_is_written(tmp_path):
    experiment(tmp_path)
    run(tmp_path, "D")
    report = json.loads((tmp_path / "D" / "id_reconciliation.json").read_text())
    for kind in ("candidate", "execution"):
        assert report[kind]["total"] == report[kind]["unique"]
        assert not report[kind]["duplicates"] + report[kind]["unresolved"]
    assert hybrid.reconcile_ids(["x::a", "x::a", "x::b"], {"x::a"}) == {
        "total": 3, "unique": 2,
        "duplicates": ["x::a"], "unresolved": ["x::b"]}


# H3, H5, M8: end to end through the real CLI on a throwaway repository.

def make_project(tmp_path):
    repo = tmp_path / "repo"
    write(repo, {
        "src/pkg/__init__.py": "",
        "src/pkg/a.py": "def f():\n    return 1\n",
        "tests/test_a.py":
            "from pkg.a import f\n\ndef test_f():\n    f()\n\n"
            "def test_other():\n    pass\n",
    })
    git(repo, "init", "-q")
    shas = []
    for number in (1, 2):
        write(repo, {"src/pkg/a.py": f"def f():\n    return {number}0\n"})
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", str(number))
        shas.append(subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True).stdout.strip())

    base, head = shas
    ids = ["tests/test_a.py::test_f", "tests/test_a.py::test_other"]
    meta = {"count": 2, "sha256": hybrid.inventory_sha256(ids)}
    for commit in shas:
        write(tmp_path / "inv", {f"{commit}.txt": "\n".join(ids) + "\n"})
    common = {"base_commit": base, "head_commit": head}
    write(tmp_path, {
        "m4.json": json.dumps({
            **common, "selection_status": "complete",
            "changed_files": ["src/pkg/a.py"],
            "selected_tests": [{"test_id": ids[0]}]}),
        "m4.provenance.json": json.dumps({
            **common, "base_inventory": meta, "head_inventory": meta,
            "selection_inventory": meta,
            "snapshot": {"snapshot_id": "s", "commit_sha": base,
                         "docker_image_digest": "sha256:" + "0" * 64,
                         "production_scope": ["src"]}}),
        "map.json": "{}",
    })

    def cli(arm, *extra):
        process = subprocess.run(
            [sys.executable, "-B", "-m", "src.run_experiment", "--arm", arm,
             "--repo", str(repo), "--base", base, "--head", head,
             "--m4-file", str(tmp_path / "m4.json"),
             "--path-map-file", str(tmp_path / "map.json"),
             "--inventory-dir", str(tmp_path / "inv"),
             "--output-dir", str(tmp_path / "out"), "--overwrite", *extra],
            cwd=ROOT, capture_output=True, text=True)
        path = tmp_path / "out" / f"arm_{arm}" / "hybrid_results.json"
        result = json.loads(path.read_text()) if path.is_file() else None
        return process, result

    return cli, base, head


def test_end_to_end_four_arms_and_artifacts(tmp_path):
    cli, base, head = make_project(tmp_path)
    for arm in "ABCD":
        process, result = cli(arm)
        assert process.returncode == 0, process.stdout + process.stderr
        assert result["execution"]["action"] == (
            "DISPATCH_SELECTION" if arm in "BD" else "DISPATCH_FULL_SUITE")
        check(result, schema("m3-selection.schema.json"))

    out = tmp_path / "out"
    symbols = json.loads((out / "changed_symbols.json").read_text())
    check(symbols, schema("changed_symbols.schema.json"))
    assert symbols["files"][0]["symbols"][0]["qualified_name"] == "f"
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert {(p["base_commit"], p["head_commit"])
            for p in manifest["phases"].values()} == {(base, head)}


@pytest.mark.parametrize("arm", ["C", "D"])
def test_analysis_timeout_broadens_and_drops_stale_static(tmp_path, arm):
    cli, _, _ = make_project(tmp_path)
    cli("D")
    process, result = cli(arm, "--analysis-timeout", "0.001")
    assert process.returncode == 0, process.stdout + process.stderr
    assert result["execution"]["action"] == "DISPATCH_FULL_SUITE"
    assert "ANALYSIS_TIMEOUT" in result["execution"]["reason_codes"]
    assert not (tmp_path / "out" / "selected_tests.json").exists()


def test_selection_timeout_dispatches_nothing(tmp_path):
    cli, _, _ = make_project(tmp_path)
    cli("D")
    process, result = cli("D", "--selection-timeout", "0.001")
    assert process.returncode == 1
    assert result is None
    assert ids_in(tmp_path / "out" / "arm_D") is None


# H4, M9: unsupported constructs are reported; resolvable ones become edges.

@pytest.mark.parametrize("source,reason", [
    ("def f(x):\n    eval(x)\n", "eval_exec"),
    ("exec('a = 1')\n", "eval_exec"),
    ("import importlib\ndef f(n):\n    importlib.import_module(n)\n",
     "dynamic_import"),
    ("def f(n):\n    __import__(n)\n", "dynamic_import"),
    ("from os.path import *\n", "wildcard_import"),
    ("pytest_plugins = ['x']\n", "pytest_plugins"),
    ("def test_a(request, n):\n    request.getfixturevalue(n)\n",
     "dynamic_fixture"),
    ("import pytest\n@pytest.mark.parametrize('u', [1], indirect=True)\n"
     "def test_a(u):\n    pass\n", "indirect_fixture"),
    ("R = {}\ndef register(fn):\n    R[fn.__name__] = fn\n    return fn\n"
     "@register\ndef handler():\n    pass\n", "decorator_registry"),
    ("def make(app):\n    @app.register\n    def h():\n        pass\n",
     "decorator_registry"),
])
def test_unsupported_constructs_are_reported(tmp_path, source, reason):
    _, unresolved = graph(tmp_path, {"m.py": source})
    assert reason in {u["reason"] for u in unresolved
                      if u["category"] == "unsupported_construct"}


def test_ordinary_decorator_is_not_a_registry(tmp_path):
    _, unresolved = graph(tmp_path, {"m.py":
        "def wrap(fn):\n    return fn\n@wrap\ndef a():\n    pass\n"})
    assert not unresolved


def test_module_level_registry_reaches_its_members(tmp_path):
    edges, _ = graph(tmp_path, {
        "reg.py": "def on_a():\n    pass\ndef on_b():\n    pass\n"
                  "TABLE = {'a': on_a, 'b': lambda: on_b()}\n",
        "use.py": "from reg import TABLE\ndef go(k):\n    TABLE[k]()\n",
    })
    assert {("use::go", "reg::on_a"), ("use::go", "reg::on_b")} <= edges


def test_re_export_chain_and_cycle(tmp_path):
    edges, _ = graph(tmp_path, {
        "pkg/__init__.py": "from .api import f\n",
        "pkg/api/__init__.py": "from .impl import f\n",
        "pkg/api/impl.py": "def f():\n    pass\n",
        "use.py": "from pkg import f\ndef go():\n    f()\n",
        "c1.py": "from c2 import z\n", "c2.py": "from c1 import z\n",
        "c3.py": "from c1 import z\ndef g():\n    z()\n",
    })
    assert ("use::go", "pkg.api.impl::f") in edges


def test_call_cycle_nested_async_and_lambda(tmp_path):
    edges, _ = graph(tmp_path, {"m.py": """
def a():
    b()
def b():
    a()
async def outer():
    async def inner():
        await a_()
    await inner()
async def a_():
    pass
def lam():
    return lambda: a()
"""})
    assert {("m::a", "m::b"), ("m::b", "m::a"), ("m::outer", "m::outer.inner"),
            ("m::outer.inner", "m::a_"), ("m::lam", "m::a")} <= edges


def test_method_on_an_expression_is_not_a_bare_function_call(tmp_path):
    edges, _ = graph(tmp_path, {"m.py":
        "def resolve():\n    pass\nclass A:\n    def run(self):\n        pass\n"
        "def f(p):\n    Path(p).resolve()\n    A().run()\n"})
    assert ("m::f", "m::resolve") not in edges
    assert ("m::f", "m::A.run") in edges


def test_usefixtures_getfixturevalue_and_autouse(tmp_path):
    edges, _ = graph(tmp_path, {
        "tests/conftest.py":
            "import pytest\n@pytest.fixture\ndef one():\n    pass\n"
            "@pytest.fixture\ndef two():\n    pass\n"
            "@pytest.fixture(autouse=True)\ndef auto():\n    pass\n",
        "tests/test_a.py":
            "import pytest\n@pytest.mark.usefixtures('one')\nclass TestA:\n"
            "    def test_a(self, request):\n"
            "        request.getfixturevalue('two')\n",
    })
    test = "tests.test_a::TestA.test_a"
    assert {(test, f"tests.conftest::{n}")
            for n in ("one", "two", "auto")} <= edges


@pytest.mark.parametrize("content", [b"def f(:\n", b"x = '\xff'\n"])
def test_unreadable_source_makes_analysis_partial(tmp_path, content):
    write(tmp_path / "repo", {"ok.py": "x = 1\n"})
    (tmp_path / "repo" / "bad.py").write_bytes(content)
    (tmp_path / "s.json").write_text('{"results": []}')
    result = run_phase3(
        tmp_path / "repo", tmp_path / "s.json", tmp_path / "i.json")
    assert result["analysis_status"] == "partial"


def test_non_utf8_change_is_a_phase_2_error(tmp_path):
    repo = tmp_path / "repo"
    write(repo, {"a.py": "x = 1\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "1")
    (repo / "a.py").write_bytes(b"# \xff\nx = 2\n")
    git(repo, "commit", "-qam", "2")
    (tmp_path / "c.json").write_text(json.dumps({
        "base_commit": "HEAD~1", "head_commit": "HEAD",
        "changed_files": [{"file": "a.py", "status": "modified"}]}))
    result = run_phase2(repo, tmp_path / "c.json", tmp_path / "s.json")
    assert any("UTF-8" in e for e in result["results"][0]["errors"])


def test_config_change_makes_analysis_partial(tmp_path):
    write(tmp_path / "repo", {"ok.py": "x = 1\n"})
    (tmp_path / "s.json").write_text(json.dumps({"results": [
        {"file": "pyproject.toml", "status": "modified", "skipped": True},
        {"file": "README.md", "status": "modified", "skipped": True}]}))
    result = run_phase3(
        tmp_path / "repo", tmp_path / "s.json", tmp_path / "i.json")
    assert result["untracked_changes"] == ["pyproject.toml"]
    assert result["analysis_status"] == "partial"


# M7: the evaluator measures what was dispatched and keeps IDs exact.

def test_evaluator_separates_candidate_and_dispatched(tmp_path):
    experiment(tmp_path, static_status="partial")
    run(tmp_path, "C", incomplete_policy="full-suite")
    (tmp_path / "fx").mkdir()
    (tmp_path / "C").rename(tmp_path / "fx" / "arm_C")
    labels = {(BASE, HEAD): {T1, "tests/t.py::test_3"}}
    row = evaluate(tmp_path / "fx", {}, (labels, None))["results"][0]
    assert row["fault_recall_percent"] == 50.0
    assert row["dispatched_fault_recall_percent"] == 100.0


# M10: the engine stays independent of the control plane.

def test_engine_imports_only_stdlib_and_itself():
    allowed = set(sys.stdlib_module_names) | {"src", "coverage"}
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            assert {n.split(".")[0] for n in names} <= allowed, path


# H6: the image runner refuses anything that is not dispatchable.

def test_image_runner_guards(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    from execute_in_image import docker_command, load_dispatch

    experiment(tmp_path, static_head=OTHER)
    run(tmp_path, "C")
    with pytest.raises(ValueError):
        load_dispatch(tmp_path / "C" / "hybrid_results.json")
    with pytest.raises(ValueError):
        docker_command("black:latest", "/w", "/e", [T1])

    experiment(tmp_path)
    run(tmp_path, "D")
    assert len(load_dispatch(tmp_path / "D" / "hybrid_results.json")[1]) == 2
    (tmp_path / "D" / "selected_ids.txt").write_text(T1 + "\n")
    with pytest.raises(ValueError):
        load_dispatch(tmp_path / "D" / "hybrid_results.json")


# Phase 1: file-change cases.

def test_delete_type_change_and_unusual_names(tmp_path):
    repo = tmp_path / "repo"
    write(repo, {"gone.py": "x = 1\n", "link.py": "y = 2\n",
                 "my mod é.py": "z = 3\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "1")
    (repo / "gone.py").unlink()
    (repo / "link.py").unlink()
    (repo / "link.py").symlink_to("my mod é.py")
    write(repo, {"my mod é.py": "z = 4\n"})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "2")

    changes = generate_report(repo, "HEAD~1", "HEAD")["changed_files"]
    assert {c["file"]: c["status"] for c in changes} == {
        "gone.py": "deleted", "link.py": "modified",
        "my mod é.py": "modified"}
