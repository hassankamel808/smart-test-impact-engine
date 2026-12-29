"""Tests for projects other than Black, on small Git repositories made here. No Docker, no network.

  python -m unittest discover -s revision-pipeline/tests -v      (from experiments/m4)

The plugin test needs Linux with pytest and Coverage.py, and is skipped elsewhere.
"""

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

M4 = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(M4), str(M4 / "revision-pipeline")]

import dynamic_selection as selector  # noqa: E402
import run_revision  # noqa: E402

SOURCE = """\
LIMIT = 3


def used(x):
    return x + LIMIT


def other(x):
    return x


class Box:
    @property
    def size(self):
        return 1

    @size.setter
    def size(self, value):
        self.v = value


def setup_table():
    return {}


TABLE = setup_table()
"""
A, B, C = "tests/test_a.py::test_used", "tests/test_a.py::test_other", "tests/test_b.py::test_size"
FILES = {"pyproject.toml": "[project]\nname = 'demo'\nversion = '1'\n[tool.pytest.ini_options]\n",
         "src/demo/core.py": SOURCE, "tests/test_a.py": "import demo\n", "tests/test_b.py": "import demo\n",
         "tests/data/case.txt": "1\n", "README.rst": "demo\n", "CHANGES.rst": "one\n"}


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t",
                           "-c", "core.autocrlf=false", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


class Repository(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        git(self.repo, "init", "-q")
        self.base = self.commit(FILES)

    def commit(self, files):
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "c")
        return git(self.repo, "rev-parse", "HEAD")


class StrictSelection(Repository):
    def select(self, changes, inventory=(A, B, C), import_time=(1, 4, 8, 23, 26)):
        head = self.commit(changes)
        core = "src/demo/core.py"
        snapshot = selector.Snapshot(
            commit=self.base, snapshot_id="0" * 64, inventory={A, B, C},
            coverage={core: {A: {5}, B: {9}, C: {15, 19}}}, fallback={}, scope=["src"],
            repository="someone/demo", import_time={core: list(import_time)})
        selection, details = selector.select(self.repo, self.base, head, snapshot, set(inventory), {A, B, C})
        return set(selection.reason), [entry["code"] for entry in details["full_suite"]]

    def source(self, old, new):
        self.assertEqual(SOURCE.count(old), 1)
        return {"src/demo/core.py": SOURCE.replace(old, new)}

    def test_function_change_selects_only_its_tests(self):
        self.assertEqual(self.select(self.source("return x + LIMIT", "return LIMIT + x")), ({A}, []))

    def test_constant_change_runs_the_full_suite(self):
        self.assertEqual(self.select(self.source("LIMIT = 3", "LIMIT = 4")), ({A, B, C}, ["MODULE_LEVEL_CHANGE"]))

    def test_signature_or_new_function_runs_the_full_suite(self):
        for old, new in (("def used(x)", "def used(x=1)"), ("class Box:", "def new():\n    pass\n\n\nclass Box:")):
            with self.subTest(new=new):
                self.assertEqual(self.select(self.source(old, new))[1], ["MODULE_LEVEL_CHANGE"])
                git(self.repo, "reset", "-q", "--hard", self.base)

    def test_comments_outside_functions_select_nothing(self):
        self.assertEqual(self.select(self.source("LIMIT = 3", "# note\nLIMIT = 3  # three")), (set(), []))

    def test_name_defined_twice_uses_the_whole_file(self):
        """The getter and the setter share a name; the getter's tests must not be lost."""
        self.assertEqual(self.select(self.source("return 1", "return 2")), ({A, B, C}, []))

    def test_function_run_at_import_time_runs_the_full_suite(self):
        self.assertIn("IMPORT_TIME_CODE", self.select(self.source("return {}", "return {1: 1}"))[1])

    def test_name_defined_twice_and_run_at_import_time(self):
        self.assertEqual(self.select(self.source("return 1", "return 2"), import_time=(15,))[1], ["IMPORT_TIME_CODE"])

    def test_uncovered_function_runs_the_full_suite(self):
        # line 23 has no per-test coverage either
        self.assertIn("NO_COVERAGE_FOR_CHANGE", self.select(self.source("return {}", "return dict()"))[1])

    def test_whole_file_changes_and_unknown_files_run_the_full_suite(self):
        cases = {"SOURCE_FILE_MOVED": {"src/demo/core.py": None},
                 "SOURCE_NOT_PARSED": self.source("LIMIT = 3", "LIMIT = = 3"),
                 "ADDED_SOURCE_FILE": {"src/demo/new.py": "x = 1\n"},
                 "TEST_DATA_CHANGED": {"tests/data/case.txt": "2\n"},
                 "TEST_SUPPORT_CHANGED": {"tests/conftest.py": "\n"},
                 "UNMAPPED_FILE": {"pyproject.toml": FILES["pyproject.toml"] + "x = 1\n"}}
        for code, change in cases.items():
            with self.subTest(code=code):
                self.assertEqual(self.select(change), ({A, B, C}, [code]))
                git(self.repo, "reset", "-q", "--hard", self.base)

    def test_deleted_test_data_runs_the_full_suite(self):
        self.assertEqual(self.select({"tests/data/case.txt": None})[1], ["TEST_DATA_CHANGED"])

    def test_top_level_documents_are_ignored(self):
        self.assertEqual(self.select({"CHANGES.rst": "two\n"}), (set(), []))
        self.assertEqual(selector.classify("src/demo/template.md", ["src"], True), "other")

    def test_changed_test_module(self):
        self.assertEqual(self.select({"tests/test_a.py": "import demo  # x\n"}), ({A, B}, []))

    def test_test_module_used_by_another_runs_the_full_suite(self):
        self.base = self.commit({"tests/test_b.py": "from test_a import helper\n"})
        self.assertEqual(self.select({"tests/test_a.py": "helper = 2\n"}), ({A, B, C}, ["SHARED_TEST_MODULE"]))


class ProjectDetection(Repository):
    def refused(self, message, head):
        errors = io.StringIO()
        with mock.patch.object(run_revision, "run", side_effect=AssertionError("pipeline started")), \
                contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            status = run_revision.main(["--repo", str(self.repo), "--base", self.base, "--commit", head])
        self.assertEqual(status, 65, errors.getvalue())
        self.assertIn(message, errors.getvalue())

    def test_settings(self):
        git(self.repo, "remote", "add", "origin", "https://github.com/Some-One/Demo.Kit.git")
        head = self.commit({"CHANGES.rst": "two\n"})
        settings = run_revision.project_settings(self.repo, self.base, head)
        self.assertEqual(settings["M4_PROJECT"], "some-one/demo.kit")
        self.assertEqual(settings["M4_SCOPE"], "src")
        self.assertEqual(settings["M4_IMAGE_REPO"], f"m4-some-one-demo-kit-{head[:12]}")

    def test_repository_names_fit_the_snapshot_schema(self):
        pattern = json.loads((M4 / "coverage-snapshot-schema.json").read_text(encoding="utf-8"))[
            "properties"]["repository"]["pattern"]
        self.assertRegex(run_revision.repository_name(self.repo), pattern)
        git(self.repo, "remote", "add", "origin", "x")
        for url, name in (("git@github.com:Own/Proj.git", "own/proj"), ("ssh://git@host:22/a/b/c", "b/c"),
                          ("https://user:secret@host.org/o/r/", "o/r"), ("/srv/_odd name", None)):
            git(self.repo, "remote", "set-url", "origin", url)
            found = run_revision.repository_name(self.repo)
            self.assertRegex(found, pattern)
            if name:
                self.assertEqual(found, name)

    def test_production_scope(self):
        scope = run_revision.production_scope
        self.assertEqual(scope(["src/a/x.py", "b/__init__.py", "setup.py"]), ["src"])
        self.assertEqual(scope(["b/__init__.py", "tests/__init__.py", "docs/__init__.py", "one.py", "setup.py",
                                "conftest.py"]), ["b", "one.py"])
        self.assertEqual(scope(["setup.py", "README"]), [])

    def test_unsuitable_projects_stop_before_anything_runs(self):
        cases = {"not an installable Python project": {"pyproject.toml": None},
                 "no test modules in a top-level tests/": {"tests/test_a.py": None, "tests/test_b.py": None},
                 "does not mention pytest": {"pyproject.toml": "[project]\nname = 'demo'\n"}}
        for message, change in cases.items():
            with self.subTest(message):
                self.refused(message, self.commit(change))
                git(self.repo, "reset", "-q", "--hard", self.base)

    def test_no_python_package(self):
        self.base = self.commit({"src/demo/core.py": None, "src/demo/core.c": "\n"})
        self.refused("no Python package", self.commit({"CHANGES.rst": "x\n"}))


class Environment(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 11), "runs in the Python 3.12 image; tomllib needs 3.11")
    def test_dependency_groups(self):
        import install_environment as install
        groups = {"tests": ["pytest", {"include-group": "Extra_Group"}], "extra-group": ["freezegun"]}
        self.assertEqual(install.group_requirements(groups, "tests"), ["pytest", "freezegun"])
        with self.assertRaises(SystemExit):
            install.group_requirements({"a": [{"include-group": "a"}]}, "a")


@unittest.skipUnless(sys.platform == "linux" and all(map(importlib.util.find_spec, ("pytest", "coverage"))),
                     "needs Linux, pytest and Coverage.py")
class CoverageGaps(unittest.TestCase):
    def test_gaps_are_found(self):
        files = {
            "src/demo.py": "def made():\n    return 1\n\n\ndef early():\n    return 2\n\n\nEARLY = early()\n",
            "tests/test_it.py": """
                import multiprocessing, os, subprocess, sys
                import pytest
                sys.path.insert(0, "src")
                import demo

                @pytest.fixture(scope="module")
                def shared():
                    return demo.made()

                @pytest.fixture(scope="module")
                def harmless():
                    return 1

                def test_first(shared): pass
                def test_second(shared): pass
                def test_harmless(harmless): demo.made()
                def test_popen(): subprocess.run([sys.executable, "-c", ""])
                def test_system(): os.system("true")
                def test_spawn():
                    p = multiprocessing.get_context("spawn").Process(target=print); p.start(); p.join()
                """}
        runner = ("import sys, tempfile, pytest; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
                  "from project_coverage import ProjectCoverage, write_config; out = Path(sys.argv[2]);"
                  "write_config(out / 'pyproject.toml', ['src']);"
                  "sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests'],"
                  " plugins=[ProjectCoverage(tempfile.mkdtemp(dir=out), out, Path('.'), ['src'])]))")
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as out:
            for name, text in files.items():
                path = Path(folder, name)
                path.parent.mkdir(exist_ok=True)
                path.write_text(textwrap.dedent(text), encoding="utf-8")
            done = subprocess.run([sys.executable, "-c", runner, str(M4), out], cwd=folder, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            gaps = json.loads(Path(out, "coverage-gaps.json").read_text(encoding="utf-8"))
        names = {node.split("::")[1]: reason for node, reason in gaps["untrusted_tests"].items()}
        self.assertEqual(set(names), {"test_first", "test_second", "test_popen", "test_system", "test_spawn"})
        self.assertIn("shared fixture", names["test_second"])
        self.assertIn(6, gaps["import_time_lines"]["src/demo.py"])
        self.assertNotIn(2, gaps["import_time_lines"]["src/demo.py"])


if __name__ == "__main__":
    unittest.main()
