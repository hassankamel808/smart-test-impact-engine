"""Regression tests for M3 static analysis and hybrid selection."""
import json
import subprocess

import pytest

from src import hybrid_selector as hybrid
from src.phase_one.change_detector import generate_report
from src.phase_three.dependency_analyzer import analyze_repository
from src.phase_four.static_test_selector import (
    load_test_inventory, select_changed_tests,
)
from src.phase_two.symbol_analyzer import run_phase2
from src.phase_two.symbol_comparator import compare_symbols
from src.phase_two.symbol_extractor import extract_symbols


def write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def graph(root, files):
    write(root, files)
    _, edges, unresolved, *_ = analyze_repository(root)
    return edges, unresolved


def git(root, *args):
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
         *args], check=True, capture_output=True,
    )


def test_rename_with_edit_keeps_both_paths_and_symbols(tmp_path):
    repo = tmp_path / "repo"
    body = "".join(f"def f{i}():\n    return {i}\n\n" for i in range(8))
    write(repo, {"a.py": body})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "1")
    (repo / "a.py").rename(repo / "b.py")
    write(repo, {"b.py": body.replace("return 3", "return 33")})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "2")

    report = generate_report(repo, "HEAD~1", "HEAD")
    change = report["changed_files"][0]
    assert (change["old_path"], change["new_path"]) == ("a.py", "b.py")
    assert len(report["base_commit"]) == len(report["head_commit"]) == 40

    (tmp_path / "c.json").write_text(json.dumps(report))
    result = run_phase2(repo, tmp_path / "c.json", tmp_path / "s.json")
    assert [s["name"] for s in result["results"][0]["symbols"]["modified"]] == ["f3"]


def test_same_method_names_and_property_pairs_stay_distinct():
    old = ("class A:\n    def run(self): pass\n"
           "class B:\n    @property\n    def x(self): return 1\n"
           "    @x.setter\n    def x(self, v): pass\n"
           "    def run(self): pass\n")
    new = old.replace("return 1", "return 2")
    changed = compare_symbols(extract_symbols(old)[0], extract_symbols(new)[0])
    names = {s["head_qualified_name"] for s in changed["modified"]}
    assert names == {"B", "B.x"}


def test_relative_import_in_init_and_no_stdlib_suffix_match(tmp_path):
    edges, _ = graph(tmp_path, {
        "src/pkg/__init__.py": "from .mod import f\nimport tokenize\n"
                               "def g():\n    f()\n    tokenize.run()\n",
        "src/pkg/mod.py": "def f():\n    pass\n",
        "src/pkg/sub/__init__.py": "",
        "src/pkg/sub/tokenize.py": "def run():\n    pass\n",
    })
    assert ("src.pkg::g", "src.pkg.mod::f") in edges
    assert not any(b.endswith("tokenize::run") for _, b in edges)


def test_inheritance_instances_prefix_dispatch_and_callbacks(tmp_path):
    edges, _ = graph(tmp_path, {"m.py": """
class Base:
    def visit(self, n):
        return getattr(self, f"visit_{n}")(n)
    def go(self):
        self.hook()

class Child(Base):
    def visit_x(self, n): pass
    def hook(self): pass

def use(apply):
    def callback(): pass
    child = Child()
    child.visit("x")
    apply(callback)
"""})
    assert {
        ("m::Base.visit", "m::Child.visit_x"),
        ("m::Base.go", "m::Child.hook"),
        ("m::use", "m::Base.visit"),
        ("m::use", "m::use.callback"),
        ("m::use", "m::Child"),
    } <= edges


def test_unknown_receiver_is_reported_not_guessed(tmp_path):
    edges, unresolved = graph(tmp_path, {"m.py": """
class A:
    def save(self): pass

def f(thing, fn):
    thing.save()
    thing.append(1)
    fn()
"""})
    assert not edges
    assert {u["category"] for u in unresolved} == {
        "internal_unresolved", "dynamic_dispatch", "external"}


def test_pytest_fixture_edges(tmp_path):
    edges, _ = graph(tmp_path, {
        "tests/conftest.py": "import pytest\n@pytest.fixture\ndef db():\n    pass\n",
        "tests/test_a.py": "def test_a(db):\n    pass\n",
    })
    assert ("tests.test_a::test_a", "tests.conftest::db") in edges


def test_changed_and_new_tests_are_selected():
    ids = ["tests/test_f.py::test_case[walrus]",
           "tests/test_f.py::test_new", "tests/test_f.py::test_old"]
    report = {"results": [{"file": "tests/data/cases/walrus.py", "status": "added"}]}
    selected, unmapped = select_changed_tests(report, ids, {ids[0], ids[2]})
    assert selected == {ids[1]: "NEW_TEST_AT_HEAD", ids[0]: "CHANGED_TEST_DATA"}
    assert not unmapped


def test_parameter_backslashes_are_preserved():
    test_id = "tests\\test_a.py::test_x[a\\nB]"
    assert hybrid.normalize_test_id(test_id) == "tests/test_a.py::test_x[a\\nB]"


@pytest.mark.parametrize("content", ["a.py::t\na.py::t\n", "not-a-test\n", ""])
def test_bad_inventory_is_rejected(tmp_path, content):
    path = tmp_path / "inv.txt"
    path.write_text(content)
    with pytest.raises(ValueError):
        load_test_inventory(path)


def test_partial_path_map_is_not_sufficient(tmp_path):
    path_map = tmp_path / "map.json"
    path_map.write_text(json.dumps({"src/a.py": ["tests/test_a.py"]}))
    inventory = {"tests/test_a.py::test_a"}
    data = {"changed_files": ["src/a.py", "src/b.py"]}
    _, report = hybrid.collect_path_fallback(data, path_map, inventory)
    assert report["unmapped_files"] == ["src/b.py"]
    assert not report["sufficient"]


BASE, HEAD = "a" * 40, "b" * 40
T1, T2, T3 = "tests/t.py::test_1", "tests/t.py::test_2", "tests/t.py::test_3"


def experiment(tmp_path, static_status="complete", static_head=HEAD,
               snapshot=BASE):
    ids = [T1, T2, T3]
    inventory = {"count": 3, "sha256": hybrid.inventory_sha256(ids)}
    for commit in (BASE, HEAD):
        write(tmp_path / "inv", {f"{commit}.txt": "\n".join(ids) + "\n"})
    common = {"base_commit": BASE, "head_commit": HEAD}
    write(tmp_path, {
        "m4.json": json.dumps({**common, "selected_tests": [{"test_id": T1}],
                               "selection_status": "complete",
                               "changed_files": ["src/a.py"]}),
        "m4.provenance.json": json.dumps({
            **common, "base_inventory": inventory,
            "head_inventory": inventory, "selection_inventory": inventory,
            "snapshot": {"snapshot_id": "s", "commit_sha": snapshot,
                         "docker_image_digest": "sha256:" + "0" * 64,
                         "production_scope": ["src"]}}),
        "static.json": json.dumps({
            "base_commit": BASE, "head_commit": static_head,
            "selection_status": static_status,
            "selected_tests": [{"test_id": T1}, {"test_id": T2}]}),
        "map.json": "{}",
    })
    return lambda arm: hybrid.run_hybrid(
        arm, tmp_path / "m4.json", tmp_path / "static.json",
        tmp_path / arm, tmp_path / "map.json", inventory_dir=tmp_path / "inv")


def test_four_arms_union_and_decisions(tmp_path):
    run = experiment(tmp_path)
    assert [run(a)["selected_tests_count"] for a in "ABCD"] == [1, 1, 2, 2]
    result = run("D")
    assert result["counts"]["overlap"] == 1
    assert result["decision_summary"] == {"RUN": 2, "SKIP": 1, "RUN_FALLBACK": 0}
    assert result["execution_safe"] is True
    assert run("C")["execution_safe"] is False


@pytest.mark.parametrize("kwargs", [
    {"static_status": "partial"},
    {"static_head": "c" * 40},
    {"snapshot": HEAD},
])
def test_bad_evidence_never_narrows_with_fallback(tmp_path, kwargs):
    run = experiment(tmp_path, **kwargs)
    result = run("D")
    assert result["analysis_completeness"] == "partial"
    assert result["selected_tests_count"] == 3
    assert result["decision_summary"]["SKIP"] == 0


def test_deleted_function_and_moved_module_reach_importers(tmp_path):
    from src.phase_three.dependency_analyzer import run_phase3

    repo = tmp_path / "repo"
    write(repo, {"new.py": "def kept():\n    pass\n",
                 "user.py": "from old import kept\nfrom new import gone\n"
                            "def a():\n    kept()\n"
                            "def b():\n    gone()\n"})
    report = {"results": [
        {"file": "new.py", "old_path": "old.py", "status": "renamed",
         "symbols": {"added": [], "modified": [],
                     "deleted": [],
                     "unchanged": [{"name": "kept", "qualified_name": "kept"}]}},
        {"file": "new.py", "status": "modified",
         "symbols": {"deleted": [{"name": "gone", "base_qualified_name": "gone"}]}},
    ]}
    (tmp_path / "s.json").write_text(json.dumps(report))
    result = run_phase3(repo, tmp_path / "s.json", tmp_path / "i.json")
    assert {f["function_id"] for f in result["affected_functions"]} == {
        "user::a", "user::b"}


@pytest.mark.parametrize("broken", [
    ["m4.json"], ["m4.provenance.json"], ["m4.json", "m4.provenance.json"],
])
@pytest.mark.parametrize("arm", ["B", "D"])
def test_missing_m4_runs_the_full_suite(tmp_path, broken, arm):
    experiment(tmp_path)
    for name in broken:
        (tmp_path / name).unlink()
    result = hybrid.run_hybrid(
        arm, tmp_path / "m4.json", tmp_path / "static.json", tmp_path / "out",
        tmp_path / "map.json", inventory_dir=tmp_path / "inv", head_commit=HEAD)
    assert result["selected_tests_count"] == 3
    assert result["decision_summary"]["SKIP"] == 0
    assert result["fallback_tier"] == "FULL_TEST_SUITE"
    # Only a hash-verified inventory is execution safe.
    assert result["execution_safe"] is ("m4.provenance.json" not in broken)


def test_corrupt_m4_json_also_falls_back(tmp_path):
    run = experiment(tmp_path)
    (tmp_path / "m4.json").write_text("{broken")
    assert run("D")["selected_tests_count"] == 3
