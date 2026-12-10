import json
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "selection_mock.json"


@pytest.fixture
def fixture_path():
    return FIXTURE


@pytest.fixture
def write_fixture(tmp_path):
    def _write(decisions, summary=None, raw=None):
        path = tmp_path / "f.json"
        if raw is not None:
            path.write_text(raw)
        else:
            data = {"decisions": decisions}
            if summary is not None:
                data["summary"] = summary
            path.write_text(json.dumps(data))
        return path

    return _write
