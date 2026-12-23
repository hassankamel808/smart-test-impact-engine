"""Contract tests for attempt.v2.schema.json v2.0.0.  Run:  python -m pytest contracts/tests -q"""
import copy
import glob
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import stie_contract as sc  # noqa: E402

def _jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


FIX = os.path.join(HERE, "..", "fixtures")
VAL = sc.validator()


def _load(p):
    d = _jl(p)
    return d if isinstance(d, list) else [d]


def test_schema_is_a_valid_json_schema():
    sc.validator()


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(FIX, "valid", "*.json"))), ids=os.path.basename)
def test_valid_fixtures_pass(path):
    for rec in _load(path):
        assert sc.validate_record(rec, VAL) == []


_EXPECT = _jl(os.path.join(FIX, "invalid", "EXPECT.json"))


@pytest.mark.parametrize("name", sorted(_EXPECT), ids=str)
def test_invalid_fixtures_fail_for_the_expected_reason(name):
    errs = sc.validate_record(_jl(os.path.join(FIX, "invalid", name)), VAL)
    assert errs, f"{name} was accepted"
    assert any(_EXPECT[name] in e for e in errs), (name, errs)


def test_every_invalid_fixture_has_an_expectation():
    files = {os.path.basename(p) for p in glob.glob(os.path.join(FIX, "invalid", "*.json"))} - {"EXPECT.json"}
    assert files == set(_EXPECT)


@pytest.mark.parametrize("outcome", ["passed", "failed", "skipped", "infrastructure_error", "partial"])
def test_each_required_outcome_has_a_valid_fixture(outcome):
    seen = {r["outcome"] for p in glob.glob(os.path.join(FIX, "valid", "*.json")) for r in _load(p)}
    assert outcome in seen


def test_retry_sequence_keeps_both_attempts_and_passes_collection_checks():
    recs = _load(os.path.join(FIX, "valid", "retry_sequence.json"))
    assert [r["attempt_number"] for r in recs] == [1, 2]
    assert [f for f in sc.check_collection(recs) if f[0] == "error"] == []


def test_duplicate_attempt_id_is_detected():
    r = _load(os.path.join(FIX, "valid", "passed.json"))[0]
    codes = {c for _, c, _ in sc.check_collection([r, copy.deepcopy(r)])}
    assert "duplicate_attempt_id" in codes


def test_broken_retry_chain_is_detected():
    a, b = _load(os.path.join(FIX, "valid", "retry_sequence.json"))
    b = copy.deepcopy(b)
    b["previous_attempt_id"] = "fx-someone-else"
    assert "retry_chain_broken" in {c for _, c, _ in sc.check_collection([a, b])}


def test_retry_gap_is_detected():
    a, b = _load(os.path.join(FIX, "valid", "retry_sequence.json"))
    assert "retry_chain_gap" in {c for _, c, _ in sc.check_collection([b])}


def test_missing_repeat_is_reported_not_passed():
    r = _load(os.path.join(FIX, "valid", "passed.json"))[0]   # repeat 1 of 3 only
    f = sc.check_collection([r])
    assert any(c == "repeat_missing" for _, c, _ in f)
    assert all(sev == "warning" for sev, c, _ in f if c == "repeat_missing")


def test_schema_version_alone_is_not_enough():
    r = _load(os.path.join(FIX, "valid", "passed.json"))[0]
    r = {"schema_version": "1.0.0", "outcome": "passed"}
    assert sc.validate_record(r, VAL), "a record with only schema_version must not validate"
