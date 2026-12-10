import pytest

from smart_test_engine.engines import (
    EngineError,
    MockSelectionEngine,
    RealSelectionEngine,
    ResultFormatError,
)


def select(path):
    return MockSelectionEngine(path).select("r", "a", "b", ["x.py"], "default")


def test_valid_fixture_loads(fixture_path):
    result = select(fixture_path)
    assert len(result["decisions"]) == 5


def test_missing_fixture(tmp_path):
    with pytest.raises(EngineError, match="not found"):
        select(tmp_path / "nope.json")


def test_malformed_json(write_fixture):
    with pytest.raises(EngineError, match="not valid JSON"):
        select(write_fixture(None, raw="{oops"))


def test_unknown_decision_rejected(write_fixture):
    path = write_fixture([{"test_id": "t", "decision": "MAYBE", "reason": "X"}])
    with pytest.raises(ResultFormatError, match="unknown decision"):
        select(path)


def test_missing_field_rejected(write_fixture):
    path = write_fixture([{"test_id": "t", "decision": "RUN"}])
    with pytest.raises(ResultFormatError, match="reason"):
        select(path)


def test_real_engine_not_implemented():
    with pytest.raises(NotImplementedError):
        RealSelectionEngine().select("r", "a", "b", [], "default")
