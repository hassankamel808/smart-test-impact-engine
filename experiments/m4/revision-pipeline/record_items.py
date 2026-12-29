"""pytest plugin: write the node IDs that will actually run (after testmon deselection).

Enabled with `-p record_items` and PYTHONPATH pointing here; writes to $M4_ITEMS_FILE.
pytest_collection_finish runs after pytest_collection_modifyitems, so deselected tests are gone.
"""

import os
from pathlib import Path


def pytest_collection_finish(session):
    target = os.environ.get("M4_ITEMS_FILE")
    if target:
        Path(target).write_text("".join(item.nodeid + "\n" for item in session.items), encoding="utf-8")
