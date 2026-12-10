from smart_test_engine.display import render_decisions
from smart_test_engine.summary import build_summary, render_terminal_summary, save_summary
import json


def dec(i, decision, reason="COVERAGE_MATCH"):
    return {"test_id": f"t{i}", "decision": decision, "reason": reason}


def make(decisions, source="mock", summary=None):
    result = {"decisions": decisions}
    if summary:
        result["summary"] = summary
    return build_summary(result, "repo", "a", "b", ["x.py"], source)


def test_normal_counts():
    s = make([dec(1, "RUN"), dec(2, "SKIP")])
    assert (s["total_tests"], s["selected_tests"], s["skipped_tests"]) == (2, 1, 1)
    assert s["selection_reduction_percent"] == 50.0


def test_zero_tests():
    s = make([])
    assert s["total_tests"] == 0 and s["selection_reduction_percent"] == 0.0
    assert "(none)" in render_decisions({"decisions": []}, "mock")


def test_all_selected():
    assert make([dec(1, "RUN"), dec(2, "RUN_FALLBACK")])["selection_reduction_percent"] == 0.0


def test_all_skipped():
    assert make([dec(1, "SKIP"), dec(2, "SKIP")])["selection_reduction_percent"] == 100.0


def test_mock_marked_simulated():
    s = make([dec(1, "RUN")])
    assert s["result_source"] == "mock" and s["is_simulated"] is True
    assert "WARNING: Results are simulated." in render_terminal_summary(s)


def test_real_not_simulated():
    s = make([dec(1, "RUN")], source="real")
    assert s["is_simulated"] is False
    assert "simulated" not in render_terminal_summary(s)


def test_source_not_copied_from_fixture():
    result = {"result_source": "real", "decisions": [dec(1, "RUN")]}
    s = build_summary(result, "r", "a", "b", [], "mock")
    assert s["result_source"] == "mock"


def test_summary_mismatch_warns():
    s = make([dec(1, "RUN")], summary={"total_tests": 99})
    assert s["total_tests"] == 1 and s["warnings"]


def test_unknown_reason_flagged():
    out = render_decisions({"decisions": [dec(1, "RUN", "WEIRD")]}, "mock")
    assert "unrecognized" in out


def test_save_summary(tmp_path):
    p = tmp_path / "sub" / "s.json"
    save_summary(make([dec(1, "RUN")]), p)
    assert json.loads(p.read_text())["selected_tests"] == 1
