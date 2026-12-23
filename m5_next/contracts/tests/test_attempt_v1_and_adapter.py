"""Tests for the M2 v1.0.0 schema and for the v1 -> 2.0.0 adapter. Run: python -m pytest contracts/tests -q"""
import glob
import json
import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "adapters"))
import stie_contract as sc  # noqa: E402
import m2_v1_to_v2 as ad  # noqa: E402

def _jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


V1 = sc.validator(sc.load_schema(os.path.join(HERE, "..", "attempt.v1.schema.json")))
V2 = sc.validator()
FIX = os.path.join(HERE, "..", "fixtures", "v1")
EXPECT = _jl(os.path.join(FIX, "invalid", "EXPECT.json"))


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(FIX, "valid", "*.json"))), ids=os.path.basename)
def test_v1_valid_fixtures_pass_v1_and_fail_v2(path):
    rec = _jl(path)
    assert sc.validate_record(rec, V1) == []
    assert sc.validate_record(rec, V2), "a 1.0.0 record must NOT validate as 2.0.0 (same version string, different shape)"


@pytest.mark.parametrize("name", sorted(EXPECT), ids=str)
def test_v1_invalid_fixtures_fail(name):
    errs = sc.validate_record(_jl(os.path.join(FIX, "invalid", name)), V1)
    assert errs and any(EXPECT[name] in e for e in errs), errs


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(FIX, "valid", "*.json"))), ids=os.path.basename)
def test_adapter_output_is_valid_2_0_0_and_keeps_original_outcome(path):
    rec = _jl(path)
    args = types.SimpleNamespace(python="3.12", pytest="9.2.0", group_total=3)
    out = ad.convert(rec, {"image_tag": "black-ref:0aa7ce6", "execution_mode": "restricted"}, "run-x", args, "2026-11-21T10:00:00Z")
    assert sc.validate_record(out, V2) == [], sc.validate_record(out, V2)
    assert out["x_m2_original_outcome"] == rec["outcome"]
    if rec["outcome"] == "missing":
        assert out["outcome"] == "partial" and out["completeness"]["status"] == "partial"   # never converted to a pass
    assert out["timing"]["started_at"] == rec["started_at"]


def test_v1_collection_checks_flag_duplicates_and_missing():
    rec = _jl(os.path.join(FIX, "valid", "m2_real_passed.json"))
    miss = _jl(os.path.join(FIX, "valid", "synthetic_missing.json"))
    codes = {c for _, c, _ in sc.check_collection_v1([rec, dict(rec)])}
    assert "duplicate_run_test" in codes
    codes = {c for _, c, _ in sc.check_collection_v1([miss])}
    assert "missing_outcome_records" in codes
