"""Hardened unit tests for validate_oracle_replay.py v2.0.0 (Audit Finding C3)."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "contracts", "tools"))
import validate_oracle_replay as vo  # noqa: E402
import stie_contract as sc  # noqa: E402

SCHEMA = sc.validator(sc.load_schema(os.path.join(HERE, "..", "..", "contracts", "fault_labels.schema.json")))
IMG = vo.CANONICAL_IMAGE_DIGEST
MAN_SHA = "b" * 64
BASE = "1" * 40
HEAD = "2" * 40
OV_FILES = {"tests/data/cases/x.py": "c" * 64}
RESTR = "uid 10001, cap-drop ALL, no-new-privileges, network none, memory 2g, cpus 2, pids 512, read-only root, tmpfs /tmp 256m, pull never"


def _write_jsonl(path, items):
    with open(path, "w", encoding="utf-8") as fh:
        for tid, out in items:
            fh.write(json.dumps({"test_id": tid, "outcome": out}) + "\n")


def _write_meta(path, run_file, role, inv, **overrides):
    meta = {
        "run_id": os.path.basename(run_file),
        "fix_id": "fix-5666",
        "tree_role": role,
        "base_sha": BASE,
        "head_sha": HEAD,
        "commit_sha": BASE if role == "overlay" else HEAD,
        "image_id": IMG,
        "execution_mode": "restricted",
        "restrictions": RESTR,
        "black_imported_from": "/out/stage/src/black/__init__.py",
        "pytest_command": "pytest -p no:cacheprovider --junitxml=/out/junit.xml -q",
        "pytest_exit_code": 1 if role == "overlay" else 0,
        "inventory_count": len(inv),
        "inventory_sha256": vo.normalized_inventory_sha256(inv),
        "staged_tree_modified": False,
        "outputs": {
            "attempt_records_sha256": vo.sha256_file(run_file),
            "stdout_log_sha256": "d" * 64,
        },
    }
    if role == "overlay":
        meta["overlay_manifest_sha256"] = MAN_SHA
        meta["overlay_file_sha256s"] = dict(OV_FILES)
    meta.update(overrides)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh)


def _build_valid_set(tmp_path, inv, n=3, meta_override_ov=None, meta_override_hd=None, ov_outcomes_fn=None):
    ov_runs, ov_metas, hd_runs, hd_metas = [], [], [], []
    for i in range(n):
        rf = str(tmp_path / f"ov_{i}.jsonl")
        items = ov_outcomes_fn(i) if ov_outcomes_fn else [(t, "failed" if t.endswith("test_bug") else "passed") for t in inv]
        _write_jsonl(rf, items)
        mp = str(tmp_path / f"ov_{i}.meta.json")
        _write_meta(mp, rf, "overlay", inv, **(meta_override_ov or {}))
        ov_runs.append(rf)
        ov_metas.append(mp)

        hf = str(tmp_path / f"hd_{i}.jsonl")
        _write_jsonl(hf, [(t, "skipped" if t.endswith("test_skip") else "passed") for t in inv])
        hmp = str(tmp_path / f"hd_{i}.meta.json")
        _write_meta(hmp, hf, "head", inv, **(meta_override_hd or {}))
        hd_runs.append(hf)
        hd_metas.append(hmp)
    return ov_runs, ov_metas, hd_runs, hd_metas


def test_authenticated_confirmed_and_exclusions_validate_schema(tmp_path):
    inv = [
        "tests/test_f.py::test_bug",
        "tests/test_f.py::test_pass",
        "tests/test_f.py::test_flaky",
        "tests/test_f.py::test_setup_err",
        "tests/test_f.py::test_skip",
    ]
    def ov_fn(i):
        return [
            ("tests/test_f.py::test_bug", "failed"),
            ("tests/test_f.py::test_pass", "passed"),
            ("tests/test_f.py::test_flaky", "failed" if i < 2 else "passed"),
            ("tests/test_f.py::test_setup_err", "error"),
            ("tests/test_f.py::test_skip", "skipped"),
        ]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(tmp_path, inv, n=3, ov_outcomes_fn=ov_fn)
    res = vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)
    assert sc.validate_record(res, SCHEMA) == [], sc.validate_record(res, SCHEMA)
    assert [x["test_id"] for x in res["fault_revealing_tests"]] == ["tests/test_f.py::test_bug"]
    assert res["fault_revealing_tests"][0]["status"] == "confirmed"
    excl = {e["test_id"]: e["exclusion_reason"] for e in res["excluded_tests"]}
    assert excl["tests/test_f.py::test_flaky"] == "flaky_or_inconsistent"
    assert excl["tests/test_f.py::test_setup_err"] == "setup_or_collection_error"
    assert excl["tests/test_f.py::test_skip"] == "skipped"


def test_rejects_wrong_image_digest(tmp_path):
    inv = ["tests/test_f.py::test_bug"]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(tmp_path, inv, meta_override_ov={"image_id": "sha256:" + "0" * 64})
    with pytest.raises(vo.OracleValidationError, match="image digest mismatch"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)


def test_rejects_unrestricted_or_wrong_import_source(tmp_path):
    inv = ["tests/test_f.py::test_bug"]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(tmp_path, inv, meta_override_ov={"execution_mode": "unrestricted"})
    with pytest.raises(vo.OracleValidationError, match="restricted"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)

    ov_r2, ov_m2, hd_r2, hd_m2 = _build_valid_set(tmp_path, inv, meta_override_ov={"black_imported_from": "/tmp/hack.py"})
    with pytest.raises(vo.OracleValidationError, match="black_imported_from"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r2, hd_r2, IMG, MAN_SHA, OV_FILES, ov_m2, hd_m2)


def test_rejects_tampered_overlay_hash_or_collection_exit_code(tmp_path):
    inv = ["tests/test_f.py::test_bug"]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(
        tmp_path, inv, meta_override_ov={"overlay_file_sha256s": {"tests/data/cases/x.py": "f" * 64}}
    )
    with pytest.raises(vo.OracleValidationError, match="overlay file hash mismatch"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)

    ov_r2, ov_m2, hd_r2, hd_m2 = _build_valid_set(tmp_path, inv, meta_override_ov={"pytest_exit_code": 2})
    with pytest.raises(vo.OracleValidationError, match="fatal pytest_exit_code=2"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r2, hd_r2, IMG, MAN_SHA, OV_FILES, ov_m2, hd_m2)


def test_rejects_duplicate_node_ids_and_missing_inventory_tests(tmp_path):
    inv = ["tests/test_f.py::test_bug", "tests/test_f.py::test_other"]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(
        tmp_path, inv, ov_outcomes_fn=lambda i: [("tests/test_f.py::test_bug", "failed"), ("tests/test_f.py::test_bug", "failed"), ("tests/test_f.py::test_other", "passed")]
    )
    with pytest.raises(vo.OracleValidationError, match="FATAL duplicate pytest node IDs"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)

    ov_r2, ov_m2, hd_r2, hd_m2 = _build_valid_set(
        tmp_path, inv, ov_outcomes_fn=lambda i: [("tests/test_f.py::test_bug", "failed")]
    )
    with pytest.raises(vo.OracleValidationError, match="head-inventory tests missing"):
        vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r2, hd_r2, IMG, MAN_SHA, OV_FILES, ov_m2, hd_m2)


def test_fewer_than_three_authenticated_repeats_marks_unverified(tmp_path):
    inv = ["tests/test_f.py::test_bug"]
    ov_r, ov_m, hd_r, hd_m = _build_valid_set(tmp_path, inv, n=1)
    res = vo.classify_oracle("fix-5666", BASE, HEAD, inv, ov_r, hd_r, IMG, MAN_SHA, OV_FILES, ov_m, hd_m)
    assert sc.validate_record(res, SCHEMA) == []
    assert res["fault_revealing_tests"][0]["status"] == "unverified"
