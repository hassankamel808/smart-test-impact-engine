"""Edge-case tests for dynamic_selection.select on small synthetic Git repositories.

Run from experiments/m4:  python -m unittest discover -s dynamic-selection-tests -v
"""

import subprocess
import sys
import tempfile
import textwrap
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dynamic_selection import (  # noqa: E402
    CHANGED_TEST_DATA, CHANGED_TEST_FILE, COVERED_CHANGED_CODE, COVERED_CHANGED_FILE,
    FULL_SUITE_FALLBACK, NEW_TEST_AT_HEAD, NO_TRUSTED_FOOTPRINT, Snapshot, cached_functions, parse_args,
    production_sources, select,
)

MODULE = textwrap.dedent("""\
    def alpha():
        x = 1
        return x


    def beta():
        y = 2
        return y
    """)
# Line numbers in MODULE: alpha body 2-3, beta body 7-8.
TESTS = ["tests/test_mod.py::test_alpha", "tests/test_mod.py::test_beta",
         "tests/test_format.py::test_simple_format[case_one]", "tests/test_other.py::test_untrusted"]


class Repo:
    def __init__(self, root):
        self.root = Path(root)
        self.run("init", "-q")

    def run(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, message="c"):
        self.run("add", "-A")
        self.run("commit", "-q", "-m", message)
        return self.run("rev-parse", "HEAD")


def snapshot_at(commit, path="src/pkg/mod.py"):
    coverage = defaultdict(lambda: defaultdict(set))
    coverage[path]["tests/test_mod.py::test_alpha"] = {2, 3}
    coverage[path]["tests/test_mod.py::test_beta"] = {7, 8}
    return Snapshot(commit=commit, snapshot_id="s" * 64, inventory=set(TESTS), coverage=coverage,
                    fallback={"tests/test_other.py::test_untrusted": "subprocess coverage missing"})


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.write("src/pkg/mod.py", MODULE)
        self.repo.write("tests/test_mod.py", "def test_alpha(): pass\ndef test_beta(): pass\n")
        self.repo.write("tests/data/cases/case_one.py", "x = 1\n")
        self.repo.write("CHANGES.md", "start\n")
        self.base = self.repo.commit("base")

    def tearDown(self):
        self.tmp.cleanup()

    def run_select(self, head_inventory=None):
        head = self.repo.commit("head")
        return select(self.repo.root, self.base, head, snapshot_at(self.base), head_inventory, set(TESTS))

    def test_modified_function_selects_only_tests_that_ran_its_body(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("x = 1", "x = 10"))
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(selection.reason["tests/test_mod.py::test_alpha"], COVERED_CHANGED_CODE)
        self.assertNotIn("tests/test_mod.py::test_beta", selection.reason)
        evidence = selection.evidence["tests/test_mod.py::test_alpha"][0]
        self.assertEqual((evidence["function"], evidence["covered_lines_in_function"]), ("alpha", [2, 3]))
        self.assertEqual(details["changed_functions"][0]["base_lines"], [2])

    def test_mandatory_fallback_is_always_included(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("x = 1", "x = 10"))
        selection, _ = self.run_select(set(TESTS))
        self.assertEqual(selection.reason["tests/test_other.py::test_untrusted"], NO_TRUSTED_FOOTPRINT)

    def test_def_line_change_falls_back_to_file_level(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("def beta():", "def beta(z=0):"))
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(selection.reason["tests/test_mod.py::test_beta"], COVERED_CHANGED_FILE)
        self.assertEqual(selection.reason["tests/test_mod.py::test_alpha"], COVERED_CHANGED_FILE)
        self.assertIn("outside any function body", details["file_level"][0]["cause"])

    def test_added_source_file_forces_full_suite(self):
        self.repo.write("src/pkg/new.py", "def gamma():\n    return 3\n")
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(details["full_suite"][0]["code"], "ADDED_SOURCE_FILE")
        self.assertEqual(set(selection.reason), set(TESTS))
        self.assertEqual(selection.reason["tests/test_mod.py::test_beta"], FULL_SUITE_FALLBACK)

    def test_deleted_source_file_uses_file_level_coverage(self):
        (self.repo.root / "src/pkg/mod.py").unlink()
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(details["file_level"][0]["cause"], "source file deleted")
        self.assertEqual(selection.reason["tests/test_mod.py::test_alpha"], COVERED_CHANGED_FILE)
        self.assertFalse(details["full_suite"])

    def test_changed_file_without_any_coverage_forces_full_suite(self):
        # Import-time code, such as a constants module, is executed outside every test's context.
        self.repo.write("src/pkg/const.py", "LIMIT = 88\n")
        self.base = self.repo.commit("constants")
        self.repo.write("src/pkg/const.py", "LIMIT = 100\n")
        selection, details = self.run_select(set(TESTS))
        self.assertEqual([c["code"] for c in details["full_suite"]], ["NO_COVERAGE_FOR_CHANGE"])
        self.assertEqual(set(selection.reason), set(TESTS))

    def test_changed_function_no_test_covers_forces_full_suite(self):
        self.repo.write("src/pkg/mod.py", MODULE + "\n\ndef gamma():\n    return 3\n")
        self.base = self.repo.commit("gamma")
        self.repo.write("src/pkg/mod.py", MODULE + "\n\ndef gamma():\n    return 4\n")
        selection, details = self.run_select(set(TESTS))
        self.assertEqual([c["code"] for c in details["full_suite"]], ["NO_COVERAGE_FOR_CHANGE"])
        self.assertEqual(set(selection.reason), set(TESTS))

    def test_source_file_moved_out_of_scope_forces_full_suite(self):
        (self.repo.root / "src/pkg/mod.py").unlink()
        self.repo.write("docs/mod.py", MODULE)
        selection, details = self.run_select(set(TESTS))
        self.assertEqual([c["code"] for c in details["full_suite"]], ["CATEGORY_CHANGED"])
        self.assertEqual(set(selection.reason), set(TESTS))

    def test_renamed_and_modified_file_maps_through_old_path(self):
        (self.repo.root / "src/pkg/mod.py").unlink()
        self.repo.write("src/pkg/renamed.py", MODULE.replace("y = 2", "y = 20"))
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(details["changes"][0]["status"], "R")
        self.assertEqual(selection.reason["tests/test_mod.py::test_beta"], COVERED_CHANGED_CODE)
        self.assertNotIn("tests/test_mod.py::test_alpha", selection.reason)
        self.assertEqual(details["changed_functions"][0]["file"], "src/pkg/mod.py")

    def test_new_test_at_head_is_selected_and_deleted_test_is_recorded(self):
        head_inventory = (set(TESTS) - {"tests/test_mod.py::test_beta"}) | {"tests/test_new.py::test_added"}
        self.repo.write("CHANGES.md", "changed\n")
        selection, details = self.run_select(head_inventory)
        self.assertEqual(selection.reason["tests/test_new.py::test_added"], NEW_TEST_AT_HEAD)
        self.assertEqual(details["deleted_tests"], ["tests/test_mod.py::test_beta"])
        self.assertNotIn("tests/test_mod.py::test_beta", selection.reason)
        self.assertEqual(details["ignored_files"], ["CHANGES.md"])

    def test_changed_test_module_selects_all_its_tests(self):
        self.repo.write("tests/test_mod.py", "def test_alpha(): assert 1\ndef test_beta(): pass\n")
        selection, _ = self.run_select(set(TESTS))
        self.assertEqual(selection.reason["tests/test_mod.py::test_alpha"], CHANGED_TEST_FILE)
        self.assertEqual(selection.reason["tests/test_mod.py::test_beta"], CHANGED_TEST_FILE)

    def test_changed_fixture_selects_matching_parametrisation(self):
        self.repo.write("tests/data/cases/case_one.py", "x = 2\n")
        selection, details = self.run_select(set(TESTS))
        self.assertEqual(selection.reason["tests/test_format.py::test_simple_format[case_one]"], CHANGED_TEST_DATA)
        self.assertFalse(details["full_suite"])

    def test_unmatched_fixture_without_head_inventory_is_partial(self):
        self.repo.write("tests/data/cases/brand_new.py", "x = 3\n")
        _, details = self.run_select(None)
        self.assertIn("UNRESOLVED_TEST_DATA", [p["code"] for p in details["partial"]])

    def test_unmatched_fixture_with_head_inventory_forces_full_suite(self):
        self.repo.write("tests/data/cases/brand_new.py", "x = 3\n")
        _, details = self.run_select(set(TESTS))
        self.assertEqual(details["full_suite"][0]["code"], "UNMATCHED_TEST_DATA")

    def test_test_support_change_forces_full_suite(self):
        self.repo.write("tests/conftest.py", "import pytest\n")
        _, details = self.run_select(set(TESTS))
        self.assertEqual(details["full_suite"][0]["code"], "TEST_SUPPORT_CHANGED")

    def test_unmapped_non_python_file_forces_full_suite(self):
        self.repo.write("pyproject.toml", "[project]\n")
        _, details = self.run_select(set(TESTS))
        self.assertEqual(details["full_suite"][0]["code"], "UNMAPPED_FILE")

    def test_status_complete_only_with_base_snapshot_and_head_inventory(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("x = 1", "x = 10"))
        _, details = self.run_select(set(TESTS))
        self.assertEqual(details["partial"], [])
        _, without_inventory = select(self.repo.root, self.base, self.repo.run("rev-parse", "HEAD"),
                                      snapshot_at(self.base), None, set(TESTS))
        self.assertEqual([p["code"] for p in without_inventory["partial"]], ["HEAD_INVENTORY_UNAVAILABLE"])

    def test_snapshot_from_another_revision_is_partial(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("x = 1", "x = 10"))
        head = self.repo.commit("head")
        _, details = select(self.repo.root, self.base, head, snapshot_at(head), set(TESTS), set(TESTS))
        self.assertEqual(details["partial"][0]["code"], "SNAPSHOT_NOT_AT_BASE")

    def cached_change(self, old, new):
        source = ("from functools import lru_cache\n\n\n@lru_cache(maxsize=8)\ndef outer(x):\n    return helper(x)\n\n\n"
                  "def helper(x):\n    return x + 1\n\n\ndef plain(x):\n    return x + 2\n")
        self.repo.write("src/pkg/cached.py", source)
        base = self.repo.commit("cached base")
        self.repo.write("src/pkg/cached.py", source.replace(old, new))
        head = self.repo.commit("cached head")
        snapshot = snapshot_at(base, "src/pkg/cached.py")
        snapshot.coverage["src/pkg/cached.py"]["tests/test_mod.py::test_beta"] = {14}  # the body of plain
        return select(self.repo.root, base, head, snapshot, set(TESTS), set(TESTS))

    def test_cached_function_change_forces_full_suite(self):
        selection, details = self.cached_change("return helper(x)", "return helper(x) * 2")
        self.assertEqual(details["full_suite"], [{"code": "CACHED_FUNCTION_CHANGED", "detail": "src/pkg/cached.py:outer"}])
        self.assertEqual(set(selection.reason), set(TESTS))

    def test_helper_called_by_cached_function_forces_full_suite(self):
        _, details = self.cached_change("return x + 1", "return x + 10")
        self.assertEqual(details["full_suite"], [{"code": "CACHED_FUNCTION_CHANGED", "detail": "src/pkg/cached.py:helper"}])

    def test_removing_the_cache_decorator_forces_full_suite(self):
        _, details = self.cached_change("@lru_cache(maxsize=8)\n", "")
        self.assertEqual(details["full_suite"][0]["code"], "CACHED_FUNCTION_CHANGED")

    def test_helper_in_another_module_called_by_cached_function_forces_full_suite(self):
        helper = "def far_helper(x):\n    return x + 1\n\n\ndef unrelated(x):\n    return x + 2\n"
        self.repo.write("src/pkg/helpers.py", helper)
        self.repo.write("src/pkg/cached.py", "from functools import cache\nfrom pkg import helpers\n\n\n"
                                             "@cache\ndef outer(x):\n    return middle(x)\n\n\n"
                                             "def middle(x):\n    return helpers.far_helper(x)\n")
        base = self.repo.commit("cached base")
        snapshot = snapshot_at(base, "src/pkg/helpers.py")
        self.repo.write("src/pkg/helpers.py", helper.replace("x + 1", "x + 10"))
        head = self.repo.commit("helper changed")
        selection, details = select(self.repo.root, base, head, snapshot, set(TESTS), set(TESTS))
        self.assertEqual(details["full_suite"],
                         [{"code": "CACHED_FUNCTION_CHANGED", "detail": "src/pkg/helpers.py:far_helper"}])
        self.assertEqual(set(selection.reason), set(TESTS))
        self.repo.write("src/pkg/helpers.py", helper.replace("x + 2", "x + 20"))
        head = self.repo.commit("unrelated changed")
        self.assertNotIn("unrelated", [n for n, _, _ in cached_functions(
            production_sources(self.repo.root, head))["src/pkg/helpers.py"]])

    def test_import_alias_is_a_known_cache_blind_spot(self):
        # Documents the remaining limitation: calls are matched by name, so an alias is not followed.
        found = cached_functions({
            "src/pkg/a.py": "from functools import cache\nfrom pkg.b import far as near\n\n\n"
                            "@cache\ndef outer(x):\n    return near(x)\n",
            "src/pkg/b.py": "def far(x):\n    return x\n"})
        self.assertEqual({path: [n for n, _, _ in spans] for path, spans in found.items()},
                         {"src/pkg/a.py": ["outer"]})

    def test_partial_evidence_never_gives_a_narrow_selection(self):
        self.repo.write("src/pkg/mod.py", MODULE.replace("x = 1", "x = 10"))
        head = self.repo.commit("head")
        for snapshot, inventory in ((snapshot_at(head), set(TESTS)), (snapshot_at(self.base), None)):
            selection, details = select(self.repo.root, self.base, head, snapshot, inventory, set(TESTS))
            self.assertTrue(details["partial"])
            self.assertEqual(details["full_suite"][-1]["code"], "PARTIAL_EVIDENCE")
            self.assertEqual(set(selection.reason), set(TESTS))

    def test_uncached_function_in_the_same_file_stays_function_level(self):
        _, details = self.cached_change("return x + 2", "return x + 20")
        self.assertEqual(details["full_suite"], [])

    def test_relative_revision_data_is_made_absolute(self):
        # A relative path used to give null or non-repository paths in the provenance files.
        args = parse_args(["clone", "--revision-data", "revision-data"])
        self.assertEqual(args.revision_data, Path("revision-data").resolve())


if __name__ == "__main__":
    unittest.main()
