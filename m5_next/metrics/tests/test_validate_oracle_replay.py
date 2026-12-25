"""Unit tests for validate_oracle_replay.py (Step 7 oracle label validation)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "contracts", "tools"))
import validate_oracle_replay as vo  # noqa: E402
import stie_contract as sc  # noqa: E402

SCHEMA = sc.validator(sc.load_schema(os.path.join(HERE, "..", "..", "contracts", "fault_labels.schema.json")))
IMG = "sha256:" + "a" * 64
MAN_SHA = "b" * 64
BASE = "1" * 40
HEAD = "2" * 40


def _write_jsonl(path, mapping):
    with open(path, "w", encoding="utf-8") as fh:
        for tid, out in mapping.items():
            fh.write(json.dumps({"test_id": tid, "outcome": out}) + "\n")


def test_confirmed_and_exclusions_validate_against_schema(tmp_path):
    inv = [
        "tests/test_f.py::test_bug",
        "tests/test_f.py::test_pass",
        "tests/test_f.py::test_preexisting",
        "tests/test_f.py::test_flaky",
        "tests/test_f.py::test_setup_err",
        "tests/test_f.py::test_skip",
        "tests/test_f.py::test_missing_run",
    ]
    ov_paths, hd_paths = [], []
    for i in range(3):
        ov_m = {
            "tests/test_f.py::test_bug": "failed",
            "tests/test_f.py::test_pass": "passed",
            "tests/test_f.py::test_preexisting": "failed",
            "tests/test_f.py::test_flaky": "failed" if i < 2 else "passed",
            "tests/test_f.py::test_setup_err": "error",
            "tests/test_f.py::test_skip": "skipped",
        }
        if i < 2:
            ov_m["tests/test_f.py::test_missing_run"] = "failed"
        p_ov = tmp_path / f"ov_{i}.jsonl"
        _write_jsonl(p_ov, ov_m)
        ov_paths.append(str(p_ov))

        hd_m = {
            "tests/test_f.py::test_bug": "passed",
            "tests/test_f.py::test_pass": "passed",
            "tests/test_f.py::test_preexisting": "failed",
            "tests/test_f.py::test_flaky": "passed",
            "tests/test_f.py::test_setup_err": "passed",
            "tests/test_f.py::test_skip": "skipped",
            "tests/test_f.py::test_missing_run": "passed",
        }
        p_hd = tmp_path / f"hd_{i}.jsonl"
        _write_jsonl(p_hd, hd_m)
        hd_paths.append(str(p_hd))

    res = vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_paths, hd_paths, IMG, MAN_SHA)
    assert sc.validate_record(res, SCHEMA) == [], sc.validate_record(res, SCHEMA)
    assert len(res["fault_revealing_tests"]) == 1
    assert res["fault_revealing_tests"][0]["test_id"] == "tests/test_f.py::test_bug"
    assert res["fault_revealing_tests"][0]["status"] == "confirmed"

    excl = {e["test_id"]: e["exclusion_reason"] for e in res["excluded_tests"]}
    assert excl["tests/test_f.py::test_preexisting"] == "pre_existing_failure"
    assert excl["tests/test_f.py::test_flaky"] == "flaky_or_inconsistent"
    assert excl["tests/test_f.py::test_setup_err"] == "setup_or_collection_error"
    assert excl["tests/test_f.py::test_skip"] == "skipped"
    assert excl["tests/test_f.py::test_missing_run"] == "infrastructure_error"


def test_fewer_than_three_repeats_marks_unverified(tmp_path):
    inv = ["tests/test_f.py::test_bug"]
    p_ov = tmp_path / "ov0.jsonl"
    p_hd = tmp_path / "hd0.jsonl"
    _write_jsonl(p_ov, {"tests/test_f.py::test_bug": "failed"})
    _write_jsonl(p_hd, {"tests/test_f.py::test_bug": "passed"})
    res = vo.classify_oracle("fix-5666", BASE, HEAD, inv, [str(p_ov)], [str(p_hd)], IMG, MAN_SHA)
    assert sc.validate_record(res, SCHEMA) == []
    assert res["fault_revealing_tests"][0]["status"] == "unverified"
