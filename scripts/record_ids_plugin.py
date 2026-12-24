"""pytest plugin: write the node IDs that actually ran (for M5's evaluator)."""
import json
import os

EXECUTED = set()


def pytest_runtest_logreport(report):
    EXECUTED.add(report.nodeid)


def pytest_sessionfinish(session):
    target = os.environ.get("EXECUTED_IDS_FILE")

    if target:
        with open(target, "w", encoding="utf-8") as file:
            json.dump(sorted(EXECUTED), file)
