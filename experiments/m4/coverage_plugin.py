"""M4 plugin for per-test coverage and execution provenance."""

import json
from pathlib import Path

import pytest
from coverage import Coverage


class PerTestCoverage:
    def __init__(self, output=Path("/out")):
        self.output = output
        self.cov = None
        self.results = {}

    def pytest_sessionstart(self, session):
        self.cov = Coverage(
            data_file=str(self.output / ".coverage"),
            config_file="/app/pyproject.toml",
            source=["src/black"],
        )
        self.cov.start()

    def pytest_collection_finish(self, session):
        ids = [item.nodeid for item in session.items]
        (self.output / "collected-test-ids.txt").write_text(
            "\n".join(ids) + "\n",
            encoding="utf-8",
        )

    def _set_test_context(self, item):
        if self.cov is not None:
            self.cov.switch_context(item.nodeid)

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item):
        self._set_test_context(item)

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_call(self, item):
        self._set_test_context(item)

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_teardown(self, item):
        self._set_test_context(item)

    def pytest_runtest_logreport(self, report):
        self.results.setdefault(report.nodeid, {})[report.when] = report.outcome

    def pytest_sessionfinish(self, session, exitstatus):
        if self.cov is not None:
            self.cov.stop()
            self.cov.save()

        (self.output / "test-results.json").write_text(
            json.dumps(
                {
                    "exit_status": int(exitstatus),
                    "tests": self.results,
                },
                indent=2,
                sort_keys=True,
            ) + "\n",
            encoding="utf-8",
        )
