"""Contract tests for fault_labels.schema.json (v1.0.0 draft)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import stie_contract as sc  # noqa: E402

SCHEMA_PATH = os.path.join(HERE, "..", "fault_labels.schema.json")
FIX_DIR = os.path.join(HERE, "..", "fixtures", "fault_labels")
VAL = sc.validator(sc.load_schema(SCHEMA_PATH))


def _jl(name):
    with open(os.path.join(FIX_DIR, name), encoding="utf-8") as fh:
        return json.load(fh)


def test_valid_synthetic_confirmed_fixture_passes():
    errs = sc.validate_record(_jl("valid_synthetic_confirmed.json"), VAL)
    assert errs == [], errs


def test_single_replay_cannot_be_marked_confirmed():
    errs = sc.validate_record(_jl("invalid_single_replay_confirmed.json"), VAL)
    assert errs, "A 1-replay label must fail confirmed validation (minimum 3 repeats required)"


def test_non_pytest_node_id_rejected():
    rec = _jl("valid_synthetic_confirmed.json")
    rec["fault_revealing_tests"][0]["test_id"] = "test_without_double_colon"
    errs = sc.validate_record(rec, VAL)
    assert errs


def test_missing_image_digest_or_short_sha_rejected():
    rec = _jl("valid_synthetic_confirmed.json")
    rec["base_sha"] = "a2673740"
    errs = sc.validate_record(rec, VAL)
    assert errs
    rec2 = _jl("valid_synthetic_confirmed.json")
    rec2["image_digest"] = "not-a-sha256-digest"
    errs2 = sc.validate_record(rec2, VAL)
    assert errs2


def test_unverified_status_allowed_with_fewer_than_three_runs():
    rec = _jl("invalid_single_replay_confirmed.json")
    rec["fault_revealing_tests"][0]["status"] = "unverified"
    errs = sc.validate_record(rec, VAL)
    assert errs == [], errs
