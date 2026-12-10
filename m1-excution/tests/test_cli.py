import json
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

from smart_test_engine.cli import app

runner = CliRunner()


@pytest.fixture
def base_args(tmp_path, fixture_path):
    return [
        "run", "--repo", str(tmp_path), "--base", "abc123", "--head", "def456",
        "--fixture", str(fixture_path),
    ]


def test_run_with_changed_file(base_args):
    r = runner.invoke(app, base_args + ["--changed-file", "src/payment.py"])
    assert r.exit_code == 0, r.output
    assert "Selected tests (3)" in r.output
    assert "Skipped tests (2)" in r.output
    assert "Reason: COVERAGE_MATCH" in r.output
    assert "Selection reduction: 40.0%" in r.output
    assert "Result source: MOCK" in r.output
    assert "WARNING: Results are simulated." in r.output


def test_missing_repo(tmp_path, fixture_path):
    r = runner.invoke(app, ["run", "--repo", str(tmp_path / "nope"), "--base", "a",
                            "--head", "b", "--changed-file", "x.py"])
    assert r.exit_code != 0 and "does not exist" in r.output


def test_repo_is_file(tmp_path):
    f = tmp_path / "f"
    f.write_text("x")
    r = runner.invoke(app, ["run", "--repo", str(f), "--base", "a", "--head", "b",
                            "--changed-file", "x.py"])
    assert r.exit_code != 0 and "directory" in r.output


@pytest.mark.parametrize("missing", ["--base", "--head"])
def test_missing_base_or_head(tmp_path, missing):
    args = ["run", "--repo", str(tmp_path), "--changed-file", "x.py"]
    if missing != "--base":
        args += ["--base", "a"]
    if missing != "--head":
        args += ["--head", "b"]
    r = runner.invoke(app, args)
    assert r.exit_code != 0


def test_no_changed_files(base_args):
    r = runner.invoke(app, base_args)
    assert r.exit_code != 0 and "No changed files" in r.output


def test_changed_files_file_and_dedupe(base_args, tmp_path):
    f = tmp_path / "changed.txt"
    f.write_text("src/a.py\n\nsrc/b.py\nsrc/a.py\n")
    r = runner.invoke(app, base_args + ["--changed-file", "src/b.py",
                                        "--changed-files-file", str(f),
                                        "--format", "json"])
    assert r.exit_code == 0, r.output
    assert json.loads(r.output)["changed_files_count"] == 2


def test_missing_changed_files_file(base_args, tmp_path):
    r = runner.invoke(app, base_args + ["--changed-files-file", str(tmp_path / "x.txt")])
    assert r.exit_code != 0 and "does not exist" in r.output


@pytest.mark.parametrize("bad", ["/etc/passwd", "../outside.py"])
def test_malformed_changed_paths(base_args, bad):
    r = runner.invoke(app, base_args + ["--changed-file", bad])
    assert r.exit_code != 0


def test_json_stdout(base_args):
    r = runner.invoke(app, base_args + ["--changed-file", "a.py", "--format", "json"])
    data = json.loads(r.output)
    assert data["result_source"] == "mock"
    assert data["is_simulated"] is True
    assert data["selected_tests"] == 3
    assert data["selection_reduction_percent"] == 40.0


def test_json_output_file(base_args, tmp_path):
    out = tmp_path / "reports" / "summary.json"
    r = runner.invoke(app, base_args + ["--changed-file", "a.py", "--format", "json",
                                        "--output", str(out)])
    assert r.exit_code == 0, r.output
    assert json.loads(out.read_text())["status"] == "success"


def test_output_requires_json(base_args, tmp_path):
    r = runner.invoke(app, base_args + ["--changed-file", "a.py",
                                        "--output", str(tmp_path / "o.json")])
    assert r.exit_code != 0 and "requires --format json" in r.output


def test_missing_fixture(tmp_path):
    r = runner.invoke(app, ["run", "--repo", str(tmp_path), "--base", "a", "--head", "b",
                            "--changed-file", "a.py", "--fixture", str(tmp_path / "no.json")])
    assert r.exit_code == 1 and "not found" in r.output


def test_real_source_non_git_repo(tmp_path):
    r = runner.invoke(app, ["run", "--repo", str(tmp_path), "--base", "a", "--head", "b",
                            "--changed-file", "a.py", "--source", "real"])
    assert r.exit_code != 0 and "Not a Git repository" in r.output


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_real_source_not_implemented(tmp_path):
    def git(*a):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t",
                        "-c", "user.email=t@t", *a], check=True, capture_output=True)
    git("init")
    (tmp_path / "f").write_text("1")
    git("add", "."); git("commit", "-m", "1")
    (tmp_path / "f").write_text("2")
    git("commit", "-am", "2")
    r = runner.invoke(app, ["run", "--repo", str(tmp_path), "--base", "HEAD~1",
                            "--head", "HEAD", "--changed-file", "f", "--source", "real"])
    assert r.exit_code == 1
    assert "not implemented" in r.output
