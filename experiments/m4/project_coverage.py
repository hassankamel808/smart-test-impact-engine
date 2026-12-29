"""Per-test coverage for projects other than Black, used by collect_snapshot.py.

Black's tests with untrustworthy coverage are a reviewed list (mapping.py). Other projects have no
such list, so this plugin finds them while collecting and writes coverage-gaps.json:
- untrusted_tests    tests that start another process, or that use a class/module/session fixture whose
                     setup ran production code (only the first test would otherwise get those lines)
- import_time_lines  production lines run before the first test, which belong to no test
"""

import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from coverage import Coverage, CoverageData

from coverage_plugin import PerTestCoverage

SHARED = "m4-shared-fixture "  # coverage context of a shared fixture's setup
PROCESS_EVENTS = {"subprocess.Popen", "os.system", "os.fork", "os.forkpty", "os.posix_spawn", "os.exec",
                  "os.spawn", "pty.spawn"}


def in_scope(path, scope):
    return path.endswith(".py") and any(path == entry or path.startswith(entry + "/") for entry in scope)


def write_config(path, scope):
    """The complete Coverage.py configuration; the project's own (omit, plugins, ...) must not hide lines."""
    source = ["."] if any(entry.endswith(".py") for entry in scope) else list(scope)
    path.write_text(f"[tool.coverage.run]\nrelative_files = true\nsource = {json.dumps(source)}\n", encoding="utf-8")


class ProjectCoverage(PerTestCoverage):
    def __init__(self, work_dir, output, root, scope):
        super().__init__(output)
        self.root, self.scope = root.resolve(), scope
        self.database = Path(work_dir) / "raw-coverage.sqlite"
        self.context = ""
        self.process_contexts = set()
        self.fixture_users = {}  # fixture name -> node IDs
        self.shared = {}         # coverage context -> fixture name
        sys.addaudithook(self._audit)
        self._watch_multiprocessing()
        # Started before pytest loads conftest.py, so that everything run at import time is seen.
        self.cov = Coverage(data_file=str(self.database), config_file=str(output / "pyproject.toml"))
        self.cov.start()

    def pytest_sessionstart(self, session):
        pass  # already started

    def _audit(self, event, args):
        if event in PROCESS_EVENTS:
            self.process_contexts.add(self.context)

    def _watch_multiprocessing(self):
        """multiprocessing's spawn method calls this directly and raises no audit event."""
        import _posixsubprocess
        original = _posixsubprocess.fork_exec

        def fork_exec(*args):
            self.process_contexts.add(self.context)
            return original(*args)

        _posixsubprocess.fork_exec = fork_exec

    def _enter(self, context):
        self.context = context
        self.cov.switch_context(context)

    def _set_test_context(self, item):
        self._enter(item.nodeid)

    def pytest_collection_finish(self, session):
        super().pytest_collection_finish(session)
        for item in session.items:
            for name in getattr(item, "fixturenames", ()):
                self.fixture_users.setdefault(name, set()).add(item.nodeid)

    @pytest.hookimpl(hookwrapper=True)
    def pytest_fixture_setup(self, fixturedef, request):
        if fixturedef.scope == "function" or not self.context:
            yield
            return
        previous, context = self.context, f"{SHARED}{fixturedef.baseid}::{fixturedef.argname}"
        self.shared[context] = fixturedef.argname
        self._enter(context)
        yield
        self._enter(previous)

    def pytest_sessionfinish(self, session, exitstatus):
        super().pytest_sessionfinish(session, exitstatus)
        shutil.copyfile(self.database, self.output / self.database.name)
        data = CoverageData(basename=str(self.output / self.database.name))
        data.read()
        sources = {}
        for measured in data.measured_files():
            path = (self.root / measured).resolve()
            if path.is_relative_to(self.root) and in_scope(path.relative_to(self.root).as_posix(), self.scope):
                sources[path.relative_to(self.root).as_posix()] = measured

        def lines(context):
            data.set_query_contexts([r"\A" + re.escape(context) + r"\Z"])
            found = {path: sorted(data.lines(measured) or ()) for path, measured in sorted(sources.items())}
            return {path: hit for path, hit in found.items() if hit}

        untrusted = {}
        for context, name in sorted(self.shared.items()):
            if context in self.process_contexts or lines(context):
                for node in self.fixture_users.get(name, ()):
                    untrusted.setdefault(node, f"shared fixture runs production code: {name}")
        for node in self.process_contexts & set(self.results):
            untrusted[node] = "starts another process"
        (self.output / "coverage-gaps.json").write_text(json.dumps(
            {"untrusted_tests": untrusted, "import_time_lines": lines("")}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
