"""Internal entry point for the pinned M2 container used by run_snapshot.sh."""

import csv
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pytest
from coverage import Coverage, CoverageData

from coverage_plugin import PerTestCoverage
from project_coverage import SHARED, ProjectCoverage, in_scope, write_config

OUT = Path("/out")
ROOT = Path("/app")
# Set by revision-pipeline/run_revision.py for projects other than Black.
PROJECT_SCOPE = tuple(filter(None, os.environ.get("M4_SCOPE", "").split(":")))
SCOPE = PROJECT_SCOPE or ("src", "action/main.py")
PYTEST_ARGS = ("-p", "no:cacheprovider", "-q", *shlex.split(os.environ.get("M4_PYTEST_ARGS", "")))
ENVIRONMENT_KEYS = ("COVERAGE_CORE", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED",
                    "SETUPTOOLS_SCM_PRETEND_VERSION", "LANG", "PYTEST_ADDOPTS", "PYTHONPATH")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class Inventory:
    def pytest_collection_finish(self, session):
        inventory = OUT / "collection-only-ids.txt"
        inventory.write_text("\n".join(item.nodeid for item in session.items) + "\n", encoding="utf-8")


class SnapshotCoverage(PerTestCoverage):
    def __init__(self, work_dir):
        super().__init__(OUT)
        self.database = Path(work_dir) / "raw-coverage.sqlite"

    def pytest_sessionstart(self, session):
        self.cov = Coverage(
            data_file=str(self.database),
            config_file=str(OUT / "pyproject.toml"),
            source=["src", "action"],
        )
        self.cov.set_option("run:relative_files", True)
        self.cov.start()

    def pytest_sessionfinish(self, session, exitstatus):
        super().pytest_sessionfinish(session, exitstatus)
        shutil.copyfile(self.database, OUT / self.database.name)


def test_ids(path):
    values = path.read_text(encoding="utf-8-sig").splitlines()
    if not values or "" in values or len(values) != len(set(values)):
        raise ValueError(f"Invalid test inventory: {path}")
    return set(values)


def export_coverage(inventory):
    data = CoverageData(basename=str(OUT / "raw-coverage.sqlite"))
    data.read()
    source_root = ROOT.resolve()
    sources = {}
    for measured in data.measured_files():
        path = (source_root / measured).resolve()
        if path.is_relative_to(source_root):
            relative = path.relative_to(source_root).as_posix()
            if in_scope(relative, SCOPE):
                sources[relative] = measured

    if not sources:
        raise ValueError("Coverage contains no approved source files")
    contexts = {c for c in data.measured_contexts() if c and not (PROJECT_SCOPE and c.startswith(SHARED))}
    if not contexts or not contexts <= inventory:
        raise ValueError("Coverage contexts do not agree with collected test IDs")
    with (OUT / "per-test-line-coverage.csv").open("w", newline="", encoding="utf-8") as lines, (
        OUT / "coverage-matrix.csv"
    ).open("w", newline="", encoding="utf-8") as matrix:
        line_writer, matrix_writer = csv.writer(lines), csv.writer(matrix)
        line_writer.writerow(["test_id", "source_file", "line_number"])
        matrix_writer.writerow(["test_id", *sorted(sources)])
        for test_id in sorted(inventory):
            data.set_query_contexts([r"\A" + re.escape(test_id) + r"\Z"])
            flags = []
            for relative, measured in sorted(sources.items()):
                hit_lines = sorted(data.lines(measured) or ())
                flags.append(int(bool(hit_lines)))
                line_writer.writerows((test_id, relative, line) for line in hit_lines)
            matrix_writer.writerow([test_id, *flags])


def artifact(name, artifact_type, tool_version):
    path = OUT / name
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"path": name, "type": artifact_type, "tool_version": tool_version,
            "size_bytes": path.stat().st_size, "sha256": checksum}


def collect(repository, commit, image, digest):
    started = datetime.now(timezone.utc)
    script = str(Path(__file__).resolve())
    commands = {
        stage: [sys.executable, script, stage, *PYTEST_ARGS, *extra]
        for stage, extra in (("collection", ["--collect-only"]), ("coverage", []))
    }
    if PROJECT_SCOPE:
        write_config(OUT / "pyproject.toml", SCOPE)
    else:
        shutil.copyfile(ROOT / "pyproject.toml", OUT / "pyproject.toml")
    with (OUT / "dependency-freeze.txt").open("w", encoding="utf-8") as lock:
        subprocess.run([sys.executable, "-m", "pip", "freeze", "--all"], stdout=lock, check=True)
    seconds = {}
    # Canonical runs reconcile against the 796-node M2 inventory. Revision runs pass their own
    # collect-only inventory (M4_EXPECTED_INVENTORY), produced by the same image beforehand.
    expected = test_ids(Path(os.environ.get("M4_EXPECTED_INVENTORY", "/m4/canonical-collected-tests.txt")))
    for stage, command in commands.items():
        begin = time.perf_counter()
        with (OUT / f"{stage}.log").open("w", encoding="utf-8") as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        seconds[stage] = time.perf_counter() - begin
        ids = "collection-only-ids.txt" if stage == "collection" else "collected-test-ids.txt"
        if test_ids(OUT / ids) != expected:
            raise ValueError(f"{stage} IDs differ from the expected inventory")

    outcomes = json.loads((OUT / "test-results.json").read_text())
    if outcomes["exit_status"] or set(outcomes["tests"]) != expected:
        raise ValueError("Coverage phase outcome reconciliation failed")
    begin = time.perf_counter()
    export_coverage(expected)
    seconds["export"] = time.perf_counter() - begin
    write_json(OUT / "timings.json", seconds)

    coverage_version = version("coverage")
    pytest_version = version("pytest")
    try:
        pytest_cov = version("pytest-cov")
    except PackageNotFoundError:
        pytest_cov = None
    mapping_tool = f"m4-collector-v2/coverage-{coverage_version}"
    manifest = {
        "schema_version": 2,
        "repository": repository,
        "commit_sha": commit,
        "collected_at": started.isoformat(),
        "environment": {
            "os": platform.system(), "architecture": platform.machine(),
            "python_version": platform.python_version(), "pytest_version": pytest_version,
            "coverage_version": coverage_version, "pytest_cov_version": pytest_cov,
            "docker": {"image": image, "digest": digest},
        },
        "configuration": {
            "test_phase": os.environ.get("M4_TEST_PHASE", "full (M2 pinned inventory)"), "optional_dependencies":
                json.loads(Path("/opt/m4-environment.json").read_text()) if PROJECT_SCOPE else ["d", "jupyter"],
            "production_scope": list(SCOPE), "collection_command": commands["collection"],
            "coverage_command": commands["coverage"], "coverage_engine": os.environ["COVERAGE_CORE"],
            "worker_count": 1, "environment_variables": {
                key: os.environ.get(key) for key in ENVIRONMENT_KEYS
            },
        },
        "artifacts": {
            "raw_coverage": artifact("raw-coverage.sqlite", "coverage-sqlite", coverage_version),
            "coverage_matrix": artifact("coverage-matrix.csv", "coverage-matrix-csv", mapping_tool),
            "per_test_mapping": artifact("per-test-line-coverage.csv", "per-test-lines-csv", mapping_tool),
            "test_inventory": artifact("collected-test-ids.txt", "pytest-nodeids", pytest_version),
            "dependency_lock": artifact("dependency-freeze.txt", "dependency-lock", version("pip")),
            "coverage_config": artifact("pyproject.toml", "coverage-config", mapping_tool),
        },
    }
    write_json(OUT / "manifest.json", manifest)


if __name__ == "__main__":
    stage, *arguments = sys.argv[1:]
    if stage == "collection":
        raise SystemExit(pytest.main(arguments, plugins=[Inventory()]))
    if stage == "coverage":
        with tempfile.TemporaryDirectory(prefix="m4-coverage-") as scratch:
            plugin = ProjectCoverage(scratch, OUT, ROOT, SCOPE) if PROJECT_SCOPE else SnapshotCoverage(scratch)
            raise SystemExit(pytest.main(arguments, plugins=[plugin]))
    if stage != "run":
        raise SystemExit(f"Unknown stage: {stage}")
    collect(*arguments)
