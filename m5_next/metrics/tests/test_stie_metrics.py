"""Edge-case tests for stie_metrics.py. Run: python -m pytest metrics/tests -q"""
import copy
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import stie_metrics as m  # noqa: E402

IDS = [f"t{i}" for i in range(10)]


def rev(**over):
    r = {"revision_id": "r1", "base_sha": "b" * 40, "head_sha": "h" * 40,
         "reference": {"complete": True, "tests": {t: "passed" for t in IDS}, "full_suite_s": 100.0, "full_suite_with_coverage_s": 320.0},
         "labels": ["t1", "t2"], "unstable_in_universe": [], "arms": {}}
    r.update(over)
    return r


def arm(**over):
    a = {"complete": True, "mode": "shadow", "selected": ["t0", "t1", "t5", "t6"], "analysis_s": 2.0, "execution_s": 40.0, "setup_s": 1.0,
         "coverage_collection_s": 300.0, "coverage_export_s": 5.0, "amortization_runs": 1, "fallback_enabled": False,
         "no_footprint": [], "unknown_evidence": []}
    a.update(over)
    return a


def one(r, name="A"):
    row, na, misses, uni = m.compute(r, name, r["arms"][name])
    return row, na, misses, uni


def test_normal_case_values():
    r = rev(arms={"A": arm()})
    row, na, misses, _ = one(r)
    assert row["status"] == "computed"
    assert row["universe_size"] == 10 and row["selected_count"] == 4
    assert row["test_reduction"] == pytest.approx(0.6)
    assert row["hits"] == 1 and row["test_level_recall"] == pytest.approx(0.5) and row["change_level_detected"] == 1
    assert misses == ["t2"]
    assert row["selected_run_speedup"] == pytest.approx(2.5)
    assert row["end_to_end_speedup"] == pytest.approx(100 / (2 + 40 + 1 + 305))
    assert row["coverage_collection_overhead_ratio"] == pytest.approx(3.2)


def test_amortization_changes_only_end_to_end():
    row, *_ = one(rev(arms={"A": arm(amortization_runs=10)}))
    assert row["end_to_end_speedup"] == pytest.approx(100 / (2 + 40 + 1 + 30.5))
    assert row["selected_run_speedup"] == pytest.approx(2.5)


def test_missing_labels_gives_na_not_100_percent():
    row, na, misses, _ = one(rev(labels=None, arms={"A": arm()}))
    assert "test_level_recall" not in row and "labels missing" in na["test_level_recall"] and misses == []


def test_empty_label_list_gives_na():
    row, na, *_ = one(rev(labels=[], arms={"A": arm()}))
    assert "test_level_recall" not in row and "no fault-revealing label" in na["test_level_recall"]


def test_zero_universe_is_not_computed():
    r = rev(arms={"A": arm()})
    r["reference"]["tests"] = {t: "skipped" for t in IDS}
    assert one(r)[0]["status"] == "not_computed_no_universe"


def test_incomplete_reference_is_not_computed_and_never_a_pass():
    r = rev(arms={"A": arm()})
    r["reference"]["complete"] = False
    assert one(r)[0]["status"] == "not_computed_reference_incomplete"


def test_incomplete_arm_is_not_computed():
    assert one(rev(arms={"A": arm(complete=False)}))[0]["status"] == "not_computed_arm_incomplete"


def test_skipped_and_excluded_tests_are_not_selectable():
    r = rev(arms={"A": arm(selected=["t0", "t1", "t9"])}, excluded_ids=["t8"])
    r["reference"]["tests"]["t9"] = "skipped"
    row, *_ = one(r)
    assert row["universe_size"] == 8 and row["selected_count"] == 2 and row["selected_not_selectable"] == 1


def test_selected_id_absent_from_reference_is_not_a_hit():
    row, *_ = one(rev(labels=["t1"], arms={"A": arm(selected=["t1", "zzz"])}))
    assert row["selected_not_in_reference"] == 1 and row["selected_count"] == 1 and row["hits"] == 1


def test_label_outside_universe_is_flagged_and_left_out_of_the_denominator():
    r = rev(labels=["t1", "t9"], arms={"A": arm(selected=["t1"])})
    r["reference"]["tests"]["t9"] = "skipped"
    row, *_ = one(r)
    assert row["labels_outside_universe"] == 1 and row["labels_in_universe"] == 1 and row["test_level_recall"] == 1.0


def test_empty_selection_flags_and_gives_no_speedup():
    row, na, misses, _ = one(rev(arms={"A": arm(selected=[], execution_s=0.0)}))
    assert row["empty_selection"] == "yes" and row["test_reduction"] == 1.0
    assert "selected_run_speedup" not in row and row["test_level_recall"] == 0.0 and len(misses) == 2


def test_end_to_end_needs_every_component():
    row, na, *_ = one(rev(arms={"A": arm(coverage_export_s=None)}))
    assert "end_to_end_speedup" not in row and "coverage_export_s" in na["end_to_end_speedup"]


def test_explicit_zero_component_is_allowed():
    row, *_ = one(rev(arms={"A": arm(coverage_export_s=0.0, coverage_collection_s=0.0)}))
    assert row["end_to_end_speedup"] == pytest.approx(100 / 43)


def test_unknown_evidence_and_unstable_counts():
    row, *_ = one(rev(unstable_in_universe=["t3", "nope"], arms={"A": arm(no_footprint=["t4"], unknown_evidence=["t4", "t5"])}))
    assert row["unstable_tests_in_universe"] == 1 and row["missing_footprint_or_unknown_evidence"] == 2


def test_fallback_only_counts_for_enforced_arms():
    data = {"revisions": [rev(arms={"A": arm(), "B": arm(mode="enforced", fallback_enabled=True, fallback_triggered=True, fallback_tier=2)}),
                          rev(revision_id="r2", arms={"A": arm(), "B": arm(mode="enforced", fallback_enabled=True, fallback_triggered=False)})]}
    rows, summary, paired, miss = m.evaluate(data, [("B", "A")], None, 0, 1)
    s = {x["arm"]: x for x in summary}
    assert s["A"]["fallback_rate"] is None and s["B"]["fallback_rate"] == pytest.approx(0.5)


def test_aggregate_uses_micro_recall_and_wilson():
    r1 = rev(labels=["t1", "t2"], arms={"A": arm(selected=["t1"])})
    r2 = rev(revision_id="r2", labels=["t3"], arms={"A": arm(selected=["t3"])})
    r3 = rev(revision_id="r3", labels=None, arms={"A": arm()})
    _, summary, *_ = m.evaluate({"revisions": [r1, r2, r3]}, [], None, 0, 1)
    s = summary[0]
    assert s["fault_revealing_pairs_hit"] == 2 and s["fault_revealing_pairs_total"] == 3 and s["test_level_recall_micro"] == pytest.approx(2 / 3)
    assert s["change_level_recall"] == 1.0 and s["revisions_with_labels"] == 2 and s["revisions_computed"] == 3


def test_all_revisions_without_labels_gives_na_recall_not_100():
    _, summary, *_ = m.evaluate({"revisions": [rev(labels=None, arms={"A": arm()})]}, [], None, 0, 1)
    assert summary[0]["test_level_recall_micro"] is None and summary[0]["change_level_recall"] is None


def test_paired_comparison_sign_and_counts():
    r1 = rev(labels=["t1"], arms={"A": arm(selected=["t1", "t2", "t3"]), "C": arm(selected=["t1"])})
    r2 = rev(revision_id="r2", labels=["t4"], arms={"A": arm(selected=["t4"]), "C": arm(selected=["t7"])})
    _, _, paired, _ = m.evaluate({"revisions": [r1, r2]}, [("C", "A")], None, 0, 1)
    p = paired[0]
    assert p["revisions_paired"] == 2 and p["test_reduction_diff_median"] == pytest.approx(0.1) and p["change_detected_only_A"] == 1 and "n < 5" in p["note"]


def test_misses_are_listed_individually_and_reviews_are_counted(tmp_path):
    r = rev(labels=["t1", "t2", "t3"], arms={"A": arm(selected=["t1"])})
    rows, summary, _, miss = m.evaluate({"revisions": [r]}, [], None, 0, 1)
    assert sorted(x["test_id"] for x in miss) == ["t2", "t3"] and summary[0]["misses_by_cause"] == "unreviewed:2"
    f = tmp_path / "mr.csv"
    f.write_text("revision_id,arm,test_id,cause_category\nr1,A,t2,missing_footprint\nr1,A,t3,\n", encoding="utf-8")
    _, summary, *_ = m.evaluate({"revisions": [r]}, [], str(f), 0, 1)
    assert summary[0]["misses_by_cause"] == "missing_footprint:1;unreviewed:1"


def test_cli_end_to_end(tmp_path):
    inp = {"schema": "stie-eval-input/1.0.0", "provenance": {"note": "test"}, "revisions": [rev(arms={"A": arm()})]}
    p = tmp_path / "in.json"
    p.write_text(json.dumps(inp), encoding="utf-8")
    sys.argv = ["x", "--input", str(p), "--out", str(tmp_path / "out"), "--pairs"]
    m.main()
    for n in ("integrated_metrics.csv", "arm_summary.csv", "paired_comparisons.csv", "misses_prefill.csv", "metrics_run.json"):
        assert (tmp_path / "out" / n).exists()


def test_wrong_input_schema_is_rejected(tmp_path):
    p = tmp_path / "in.json"
    p.write_text(json.dumps({"schema": "other", "revisions": []}), encoding="utf-8")
    sys.argv = ["x", "--input", str(p), "--out", str(tmp_path / "o")]
    with pytest.raises(SystemExit):
        m.main()


def test_labels_outside_the_selector_inventory_are_reported_and_still_count_as_misses():
    r = rev(labels=["t1", "t9"], arms={"A": arm(selected=["t1"], inventory=[f"t{i}" for i in range(9)])})   # t9 is new at head, absent from the snapshot
    row, na, misses, _ = one(r)
    assert row["test_level_recall"] == pytest.approx(0.5) and misses == ["t9"]
    assert row["labels_outside_selector_inventory"] == 1 and row["test_level_recall_within_inventory"] == pytest.approx(1.0)


def test_all_labels_outside_inventory_gives_na_for_the_within_inventory_recall():
    row, na, *_ = one(rev(labels=["t9"], arms={"A": arm(selected=["t1"], inventory=["t0", "t1"])}))
    assert "test_level_recall_within_inventory" not in row and "outside" in na["test_level_recall_within_inventory"]


def test_miss_evidence_pack_suggests_but_never_fills_the_cause(tmp_path):
    import miss_evidence_pack as mp
    mapping = tmp_path / "map.csv"
    mapping.write_text("test_id,mapping_status,covered_files,fallback_reason,outcome\n"
                       "tests/test_a.py::a,mapped,src/black/x.py,,passed\n"
                       "tests/test_b.py::b,missing,,Windows branch,passed\n"
                       "tests/test_blackd.py::c,mapped,src/blackd/__init__.py,,passed\n", encoding="utf-8")
    fx = tmp_path / "fix.csv"
    fx.write_text("fix_id,fix_sha,production_files\nfix-1,abcdef1234567890,src/black/y.py\n", encoding="utf-8")
    ms = tmp_path / "miss.csv"
    ms.write_text("revision_id,head_sha,changed_source,test_id,arm,cause_category\n"
                  "fix-1,abcdef1234567890,,tests/test_a.py::a,A,\nfix-1,abcdef1234567890,,tests/test_b.py::b,A,\n"
                  "fix-1,abcdef1234567890,,tests/test_blackd.py::c,A,\nfix-1,abcdef1234567890,,tests/test_new.py::n,A,\n", encoding="utf-8")
    out = tmp_path / "o.csv"
    sys.argv = ["x", "--misses", str(ms), "--mapping", str(mapping), "--fix-shas", str(fx), "--out", str(out)]
    mp.main()
    import csv as _csv
    with open(out, encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    assert [r["suggested_category"] for r in rows] == ["unmapped_change", "missing_or_incomplete_footprint", "dynamic_behavior", "stale_snapshot"]
    assert all(r["cause_category"] == "" for r in rows)


# ---------------- v1.1.0 regression tests (P1.1)

def test_duration_weighted_reduction_and_missing_duration():
    durs = {f"t{i}": float(i + 1) for i in range(10)}  # total = 55
    r = rev(arms={"A": arm(selected=["t0", "t9"])})    # selected dur = 1 + 10 = 11 -> 1 - 11/55 = 0.8
    r["reference"]["test_durations_s"] = durs
    row, na, *_ = one(r)
    assert row["duration_weighted_reduction"] == pytest.approx(0.8)

    r2 = rev(arms={"A": arm(selected=["t0"])})
    r2["reference"]["test_durations_s"] = {"t0": 1.0}  # missing 9 tests
    row2, na2, *_ = one(r2)
    assert "duration_weighted_reduction" not in row2
    assert "duration_weighted_reduction" in na2


def test_relative_time_saved_reported_separately():
    r = rev(arms={"A": arm(execution_s=40.0, analysis_s=2.0, setup_s=1.0, coverage_collection_s=300.0, coverage_export_s=5.0)})
    row, *_ = one(r)
    assert row["selected_run_relative_time_saved"] == pytest.approx((100.0 - 40.0) / 100.0)
    assert row["end_to_end_relative_time_saved"] == pytest.approx((100.0 - 348.0) / 100.0)


def test_storage_db_rerun_worker_metrics_and_na():
    r = rev(arms={"A": arm(storage_bytes=1024, db_size_bytes=2048, rerun_cost_s=12.5, worker_seconds=45.0)})
    row, na, *_ = one(r)
    assert row["storage_bytes"] == 1024
    assert row["db_size_bytes"] == 2048
    assert row["rerun_cost_s"] == 12.5
    assert row["worker_seconds"] == 45.0

    row2, na2, *_ = one(rev(arms={"A": arm()}))
    for k in ("storage_bytes", "db_size_bytes", "rerun_cost_s", "worker_seconds"):
        assert row2[k] is None and k in na2


def test_duplicate_ids_reported_and_rejected_in_strict_mode():
    r = rev(labels=["t1", "t1", "t2"], arms={"A": arm(selected=["t0", "t0", "t1"])})
    row, *_ = one(r)
    assert row["duplicate_selected_ids_count"] == 1
    assert row["duplicate_selected_ids"] == "t0"
    assert row["duplicate_labels_count"] == 1
    assert row["duplicate_labels"] == "t1"
    with pytest.raises(ValueError, match="Duplicate node IDs"):
        m.compute(r, "A", r["arms"]["A"], strict_duplicates=True)


def test_duplicate_json_object_keys_detected():
    raw = '{"schema":"stie-eval-input/1.1.0","a":1,"a":2}'
    data, dup_keys = m.parse_json_no_duplicate_keys(raw)
    assert data["a"] == 2 and dup_keys == ["a"]


def test_paired_end_to_end_speedup_comparison():
    r1 = rev(arms={"A": arm(execution_s=50.0, analysis_s=0.0, setup_s=0.0, coverage_collection_s=0.0, coverage_export_s=0.0),
                   "C": arm(execution_s=20.0, analysis_s=5.0, setup_s=0.0, coverage_collection_s=0.0, coverage_export_s=0.0)})
    # A e2e_speedup = 100/50 = 2.0 (saved 0.50); C e2e_speedup = 100/25 = 4.0 (saved 0.75)
    _, _, paired, _ = m.evaluate({"revisions": [r1]}, [("C", "A")], None, 0, 1)
    p = paired[0]
    assert p["end_to_end_speedup_pairs"] == 1
    assert p["end_to_end_speedup_ratio_median"] == pytest.approx(2.0)
    assert p["end_to_end_relative_time_saved_diff_median"] == pytest.approx(0.25)


def test_stage_d_xml_preserves_error_vs_failure_and_logs_duplicates(tmp_path):
    import stage_d_to_eval_input as sd
    xml = tmp_path / "sample.xml"
    xml.write_text(
        '<testsuite>'
        '<testcase classname="tests.test_a" name="test_fail" time="1.0"><failure message="boom"/></testcase>'
        '<testcase classname="tests.test_a" name="test_err" time="2.0"><error message="setup"/></testcase>'
        '<testcase classname="tests.test_a" name="test_dup" time="0.5"/>'
        '<testcase classname="tests.test_a" name="test_dup" time="1.5"><error message="teardown"/></testcase>'
        '<testcase classname="tests.test_a" name="test_skip" time="0.1"><skipped message="win"/></testcase>'
        '</testsuite>',
        encoding="utf-8",
    )
    outcomes, times, dup_ids = sd.read(str(xml))
    assert outcomes["tests/test_a.py::test_fail"] == "failed"
    assert outcomes["tests/test_a.py::test_err"] == "error"
    assert outcomes["tests/test_a.py::test_dup"] == "error"
    assert outcomes["tests/test_a.py::test_skip"] == "skipped"
    assert times["tests/test_a.py::test_dup"] == 1.5
    assert dup_ids == ["tests/test_a.py::test_dup"]

    # Ensure error outcomes are counted separately and NOT selectable in universe
    r = {"revision_id": "rx", "base_sha": "b"*40, "head_sha": "h"*40,
         "reference": {"complete": True, "tests": outcomes, "test_durations_s": times, "duplicate_test_ids": dup_ids, "full_suite_s": 5.0},
         "labels": ["tests/test_a.py::test_fail"], "arms": {"A": arm(selected=["tests/test_a.py::test_fail", "tests/test_a.py::test_err"])}}
    row, *_ = m.compute(r, "A", r["arms"]["A"])
    assert row["reference_failed"] == 1
    assert row["reference_error"] == 2
    assert row["reference_skipped"] == 1
    assert row["reference_duplicate_ids_count"] == 1
    assert row["universe_size"] == 1
    assert row["selected_count"] == 1
    assert row["selected_not_selectable"] == 1
