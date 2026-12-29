"""Tests for arbitrary base/head pairs. No Docker: evidence comes from the frozen revision data.

  BLACK_CLONE=/path/to/black python -m unittest discover -s revision-pipeline/tests -v

Run from experiments/m4. The unlisted pair 4724f13b..4799e340 spans three commits, and all evidence
except testmon exists for it. testmon's files are borrowed from fix-5666 to test the format only;
the pairs produced here live in a temporary folder and are deleted.
"""

import contextlib
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

M4 = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(M4), str(M4 / "revision-pipeline")]

import build_stage_d_handoff as handoff  # noqa: E402
import dynamic_selection as selector  # noqa: E402
import run_revision  # noqa: E402
import validate_dynamic_selection as validation  # noqa: E402

BLACK = os.environ.get("BLACK_CLONE", "")
HISTORICAL = M4 / "revision-data"
BASE = "4724f13b7c6e246fc015d809f14b3de605819496"
HEAD = "4799e3405c070545855722647cbc965eb527b41e"


def shape(value, path=""):
    """Every field path with its JSON type; keys that are data (test IDs) are collapsed."""
    if isinstance(value, dict):
        found = {f"{path}:object"}
        for key, item in value.items():
            found |= shape(item, f"{path}.{'<id>' if '::' in key else key}")
        return found
    if isinstance(value, list):
        return {f"{path}:array"}.union(*(shape(item, f"{path}[]") for item in value))
    return {f"{path}:{type(value).__name__}"}


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def header(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return next(csv.reader(stream))


def cli(*args):
    """(exit code, stderr) of run_revision with any attempt to start the pipeline turned into a failure."""
    errors = io.StringIO()
    with mock.patch.object(run_revision, "run", side_effect=AssertionError("pipeline started")), \
            contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
        return run_revision.main([str(a) for a in args]), errors.getvalue()


@unittest.skipUnless(BLACK, "set BLACK_CLONE to a clone of psf/black")
class HistoricalFixes(unittest.TestCase):
    def regenerate(self, module, folder):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(module, "OUT", Path(out)), \
                mock.patch.object(sys, "argv", ["x", BLACK]), contextlib.redirect_stdout(io.StringIO()):
            module.main()
            files = sorted(Path(out).iterdir())
            self.assertTrue(files)
            for path in files:
                self.assertEqual(normalized(path), normalized(M4 / folder / path.name), path.name)
            return {path.name for path in files}

    def test_five_dynamic_selections_are_unchanged(self):
        names = self.regenerate(selector, "dynamic-selection")
        self.assertEqual(len(names), 16)

    def test_stage_d_handoff_is_unchanged(self):
        self.assertEqual(len(self.regenerate(handoff, "stage-d-handoff")), 6)


@unittest.skipUnless(BLACK, "set BLACK_CLONE to a clone of psf/black")
class UnlistedPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(dir=M4, prefix=".pair-test-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.fix = run_revision.fix_id_for(BLACK, BASE, HEAD)
        cls.pair = cls.root / "one"
        cls.stage(cls.pair)
        with contextlib.redirect_stdout(io.StringIO()):
            run_revision.generate(Path(BLACK), cls.pair, cls.fix, BASE, HEAD)

    @classmethod
    def stage(cls, pair):
        data = pair / "revision-data"
        (data / "logs").mkdir(parents=True)
        (data / "inventories").mkdir()
        shutil.copytree(HISTORICAL / "snapshots" / BASE, data / "snapshots" / BASE)
        for sha in (BASE, HEAD):
            shutil.copyfile(HISTORICAL / "inventories" / f"{sha}.txt", data / "inventories" / f"{sha}.txt")
        shutil.copytree(HISTORICAL / "testmon" / "fix-5666", data / "testmon" / cls.fix)

    def load(self, suffix):
        return json.loads((self.pair / "dynamic-selection" / f"{self.fix}{suffix}").read_text(encoding="utf-8"))

    def test_pair_is_not_one_of_the_five(self):
        self.assertNotIn(self.fix, {row[0] for row in handoff.FIXES})
        self.assertRegex(self.fix, r"^fix-[0-9]+$")

    def test_same_file_names(self):
        for folder in ("dynamic-selection", "stage-d-handoff"):
            expected = {p.name.replace("fix-5666", self.fix) for p in (M4 / folder).iterdir()
                        if p.name != "README.md" and (not p.name.startswith("fix-") or p.name.startswith("fix-5666"))}
            self.assertEqual({p.name for p in (self.pair / folder).iterdir()}, expected)

    def test_json_fields_and_types_are_ones_the_five_use(self):
        for suffix in (".json", ".provenance.json", ".trace.json"):
            known, required = set(), None
            for fix, _, _ in handoff.FIXES:
                document = json.loads((M4 / "dynamic-selection" / f"{fix}{suffix}").read_text(encoding="utf-8"))
                known |= shape(document)
                required = set(document) if required is None else required
                self.assertEqual(set(document), required)
            document = self.load(suffix)
            self.assertEqual(list(document), list(json.loads(
                (M4 / "dynamic-selection" / f"fix-5666{suffix}").read_text(encoding="utf-8"))), "field order")
            self.assertEqual(shape(document) - known, set(), suffix)

    def test_snapshot_provenance_fields_match(self):
        old, new = (json.loads((folder / "snapshot-provenance.json").read_text(encoding="utf-8"))
                    for folder in (M4 / "stage-d-handoff", self.pair / "stage-d-handoff"))
        self.assertEqual(shape(old), shape(new))
        self.assertEqual(new["commit_sha"], BASE)
        self.assertTrue((M4.parent.parent / new["manifest"]).is_file())

    def test_csv_columns_and_order(self):
        for folder in ("dynamic-selection", "stage-d-handoff"):
            for path in (M4 / folder).glob("*.csv"):
                self.assertEqual(header(self.pair / folder / path.name), header(path), path.name)

    def test_provenance_names_the_supplied_commits(self):
        for suffix in (".json", ".provenance.json", ".trace.json"):
            document = self.load(suffix)
            self.assertEqual((document["base_commit"], document["head_commit"]), (BASE, HEAD))
        provenance = self.load(".provenance.json")
        self.assertEqual(provenance["snapshot"]["commit_sha"], BASE)
        self.assertEqual(provenance["selection_status"], "complete")
        for side, sha in (("base", BASE), ("head", HEAD)):
            self.assertTrue(provenance[f"{side}_inventory"]["path"].endswith(f"{sha}.txt"))
        for path in (self.pair / "stage-d-handoff").glob("*.csv"):
            with path.open(newline="", encoding="utf-8") as stream:
                for row in csv.DictReader(stream):
                    self.assertEqual({row.get("base_sha", BASE), row.get("parent_sha", BASE)}, {BASE})
                    self.assertEqual({row.get("head_sha", HEAD), row.get("fix_sha", HEAD)}, {HEAD})

    def test_validator_and_checksums(self):
        self.assertEqual(subprocess.run([sys.executable, str(M4 / "validate_dynamic_selection.py"),
                                         str(self.pair / "dynamic-selection")], capture_output=True).returncode, 0)
        lines = (self.pair / "revision-data/SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), sum(p.is_file() for p in (self.pair / "revision-data").rglob("*")) - 1)

    def test_missing_evidence_is_not_replaced_by_another_revision(self):
        data = self.root / "broken" / "revision-data"
        shutil.copytree(self.pair / "revision-data" / "inventories", data / "inventories")
        for script in ("dynamic_selection.py", "build_stage_d_handoff.py"):
            result = subprocess.run(
                [sys.executable, str(M4 / script), BLACK, "--revision-data", str(data), "--fix-id", self.fix,
                 "--base", BASE, "--head", HEAD, "--out", str(self.root / "broken-out")], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Incomplete evidence", result.stderr)
        self.assertFalse((self.root / "broken-out").exists())

    def test_failed_generation_is_not_published(self):
        staging, final = self.root / "staging", self.root / "final" / "pair"
        (staging / "revision-data/logs").mkdir(parents=True)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(run_revision.PipelineError):
            run_revision.publish(Path(BLACK), staging, final, self.fix, BASE, HEAD)
        self.assertFalse(final.exists())
        self.assertTrue(staging.exists())

    def test_historical_output_folders_are_refused(self):
        for script, folder in (("dynamic_selection.py", "dynamic-selection"),
                               ("build_stage_d_handoff.py", "stage-d-handoff")):
            result = subprocess.run(
                [sys.executable, str(M4 / script), BLACK, "--fix-id", self.fix, "--base", BASE, "--head", HEAD,
                 "--out", str(M4 / folder)], capture_output=True, text=True)
            self.assertIn("refusing to overwrite", result.stderr)


@unittest.skipUnless(BLACK, "set BLACK_CLONE to a clone of psf/black")
class InvalidInput(unittest.TestCase):
    def fails(self, code, message, *args):
        status, errors = cli(*args)
        self.assertEqual(status, code, errors)
        self.assertIn(message, errors)

    def test_not_a_git_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            self.fails(65, "not a readable Git repository", "--repo", folder, "--base", BASE, "--commit", HEAD)

    def test_unknown_and_malformed_commits(self):
        for bad in ("deadbeef" * 5, "main", "xyz", "--all"):
            self.fails(65, "--base", "--repo", BLACK, f"--base={bad}", "--commit", HEAD)
            self.fails(65, "--commit", "--repo", BLACK, "--base", BASE, f"--commit={bad}")

    def test_a_tree_is_not_a_commit(self):
        tree = run_revision.git(BLACK, "rev-parse", f"{BASE}^{{tree}}").stdout.strip()
        self.fails(65, "is not a commit", "--repo", BLACK, "--base", tree, "--commit", HEAD)

    def test_identical_commits_even_when_abbreviated(self):
        self.fails(65, "same commit", "--repo", BLACK, "--base", BASE, "--commit", BASE[:10])

    def test_a_project_without_tests_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            def commit(text):
                Path(folder, "pyproject.toml").write_text(text, encoding="utf-8")
                for args in (("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")):
                    subprocess.run(["git", "-C", folder, *args], check=True, capture_output=True)
                return run_revision.git(folder, "rev-parse", "HEAD").stdout.strip()
            subprocess.run(["git", "init", "-q", folder], check=True)
            shas = [commit(f'[project]\nname = "other"\nversion = "{n}"\n[tool.x]\nname = "black"\n') for n in (1, 2)]
            self.fails(65, "no test modules", "--repo", folder, "--base", shas[0], "--commit", shas[1])

    def test_bad_inventory_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "ids.txt")
            common = ("--repo", BLACK, "--base", BASE, "--commit", HEAD, "--head-inventory", path)
            self.fails(65, "not found", *common)
            for text in ("", "tests/a.py::t\ntests/a.py::t\n", "no node id\n"):
                path.write_text(text, encoding="utf-8")
                self.fails(65, "unique pytest node IDs", *common)

    def test_output_root_outside_the_repository_or_historical(self):
        common = ("--repo", BLACK, "--base", BASE, "--commit", HEAD, "--output-root")
        with tempfile.TemporaryDirectory() as folder:
            self.fails(64, "must be inside", *common, folder)
        self.fails(64, "historical", *common, M4 / "revision-data")

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory(dir=M4, prefix=".pair-test-") as folder:
            Path(folder, "black", f"{BASE[:12]}-{HEAD[:12]}").mkdir(parents=True)
            self.fails(74, "already exists", "--repo", BLACK, "--base", BASE, "--commit", HEAD, "--output-root", folder)

    def test_fix_id_uses_the_pull_request_only_for_a_direct_parent(self):
        for fix, _, head in handoff.FIXES:
            parent = run_revision.git(BLACK, "rev-parse", f"{head}^").stdout.strip()
            self.assertEqual(run_revision.fix_id_for(BLACK, parent, head), fix)
        self.assertNotEqual(run_revision.fix_id_for(BLACK, BASE, HEAD), "fix-5666")


if __name__ == "__main__":
    unittest.main()
