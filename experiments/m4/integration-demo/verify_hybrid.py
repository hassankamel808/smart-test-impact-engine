"""Check the M3/M4 Hybrid demonstration outputs written by run_demo.sh (leader review 2, point 8).

Usage: python verify_hybrid.py RESULTS_DIR --inventory HEAD_INVENTORY

Each check is PASS, FAIL or FINDING. FINDING records M3 behaviour that the leader asked about and
that M4 must not change itself. The exit status is 1 if any PASS/FAIL check fails.
"""

import argparse
import json
import sys
from pathlib import Path

from hybrid_to_pytest_ids import normalize_test_id


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def text(path):
    p = Path(path)
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--inventory", type=Path, required=True)
    args = parser.parse_args()
    R = args.results
    checks = []

    def check(cid, requirement, ok, detail, kind="check"):
        result = ("PASS" if ok else "FAIL") if kind == "check" else "FINDING"
        checks.append({"id": cid, "requirement": requirement, "result": result, "detail": detail})

    m4 = load(R / "inputs/m4_results.json")
    static = load(R / "inputs/static_selected_tests.json")
    prov = load(R / "inputs/m4_provenance.json")
    m4_norm = {normalize_test_id(t["test_id"]) for t in m4["selected_tests"]}
    st_norm = {normalize_test_id(t["test_id"] if isinstance(t, dict) else t) for t in static["selected_tests"]}
    union = m4_norm | st_norm

    committed = text(R / "m3-hybrid_selector.committed.sha256").split()[0]
    used = text(R / "m3-hybrid_selector.sha256").split()[0]
    check("m3-unmodified", "M3's hybrid_selector.py is run exactly as committed",
          committed == used, f"sha256 {used}")

    log_c = text(R / "both-arm-C/hybrid.log")
    hc = load(R / "both-arm-C/hybrid_results.json")
    check("m4-accepted", "M3 accepts M4's input", "M4: loaded successfully." in log_c,
          f"M4 file: {m4['selected_tests_count']} tests, status {m4['selection_status']}")
    check("m3-static-accepted", "M3 accepts its own static input for the same pair",
          "Static Analysis: loaded successfully." in log_c, f"static file: {len(static['selected_tests'])} tests")
    same_pair = (m4["base_commit"], m4["head_commit"]) == (static["base_commit"], static["head_commit"])
    check("commit-compatibility", "Both inputs name the same full base/head SHAs and M3's check passes",
          same_pair and "Commit validation failed" not in log_c
          and (hc["base_commit"], hc["head_commit"]) == (m4["base_commit"], m4["head_commit"]),
          f"base {m4['base_commit']} head {m4['head_commit']}")

    ids = [t["test_id"] for t in hc["selected_tests"]]
    check("normalized-deduplicated", "Hybrid IDs are normalised and unique",
          len(ids) == len(set(ids)) and all(normalize_test_id(i) == i for i in ids)
          and hc["m4_tests_count"] == len(m4_norm) and hc["static_tests_count"] == len(st_norm),
          f"{len(ids)} IDs; M4 {len(m4['selected_tests'])} raw -> {len(m4_norm)} normalised; "
          f"static {len(static['selected_tests'])} raw -> {len(st_norm)} normalised")
    check("union", "Arm C Hybrid result is exactly the union of M3 and M4 selections",
          set(ids) == union and not hc["fallback_flag"],
          f"|M4| {len(m4_norm)} + |static| {len(st_norm)} - overlap {len(m4_norm & st_norm)} = {len(union)}; Hybrid {len(ids)}")

    per_test = hc["per_test_reason_code"]
    m4_reason = {normalize_test_id(t["test_id"]): t["reason"] for t in m4["selected_tests"]}
    reasons_kept = all(m4_reason[i] in per_test.get(i, []) for i in m4_reason)
    static_tagged = all("STATIC_DEPENDENCY" in per_test.get(i, []) for i in st_norm)
    check("per-test-reasons", "Each test's source (dynamic coverage, static dependency) is visible",
          reasons_kept and static_tagged, "M4 reason codes and STATIC_DEPENDENCY kept per test")

    status_kept = (m4["selection_status"] == "complete" or
                   f"M4 selection status is '{m4['selection_status']}'" in (hc["completeness_reason"] or ""))
    check("m4-status-preserved", "M4's selection_status reaches the Hybrid output",
          status_kept, f"M4 status {m4['selection_status']}; Hybrid analysis_completeness "
          f"{hc['analysis_completeness']}: {hc['completeness_reason']}")
    hybrid_text = json.dumps(hc)
    carried = {
        "fallback_reason": m4["fallback_reason"] in hybrid_text,
        "snapshot_id": prov["snapshot"]["snapshot_id"] in hybrid_text if "snapshot" in prov else False,
    }
    check("m4-fallback-provenance-carried",
          "M4 fallback_reason and snapshot identity are carried into the Hybrid output",
          all(carried.values()),
          f"carried: {carried}. M3's output has no field for them today; they stay in m4_results.json "
          f"and m4_provenance.json next to it. Proposed for M3: copy m4.fallback, m4.fallback_reason and a "
          f"provenance reference into hybrid_results.json.", kind="finding")

    res = load(R / "execution/id-resolution.json")
    raw_exit = int(text(R / "execution/raw-ids-collect.exit_code") or -1)
    check("raw-hybrid-ids-not-executable", "M3's final test_id form can be given to pytest as is",
          raw_exit == 0,
          f"pytest --collect-only on the first 3 Hybrid IDs exited {raw_exit}; test_file forms in the "
          f"Hybrid output: {res['test_file_forms_in_hybrid_output']}", kind="finding")
    py_exit = int(text(R / "execution/pytest.exit_code") or -1)
    junit = text(R / "execution/junit.xml")
    import re
    m = re.search(r'tests="(\d+)"', junit)
    ran = int(m.group(1)) if m else -1
    unresolved = set(res["unresolved"])
    m4_unresolved = sorted(unresolved & m4_norm)
    check("execution-m4", "Every M4-selected test resolves to a pytest node ID and runs in the pinned head image",
          not m4_unresolved and py_exit == 0 and ran == res["pytest_node_ids"],
          f"M4 IDs unresolved: {m4_unresolved or 'none'}; resolved selection ran: pytest exit {py_exit}, "
          f"JUnit tests {ran} of {res['pytest_node_ids']} node IDs")
    static_unresolved = sorted(unresolved - m4_norm)
    causes = res.get("unresolved_causes", {})
    check("execution-hybrid", "Every final Hybrid ID can be consumed by the execution layer",
          not unresolved,
          f"{res['hybrid_ids']} Hybrid IDs -> {res['resolution_counts']} -> {res['pytest_node_ids']} node IDs. "
          f"Unresolved, all from M3's static input: "
          + "; ".join(f"{i} ({causes.get(i, '?')})" for i in static_unresolved))

    # M3 unavailable, M4 partial
    sc = load(R / "static-missing-arm-C/hybrid_results.json")
    sd = load(R / "static-missing-arm-D/hybrid_results.json")
    sc_ids = {t["test_id"] for t in sc["selected_tests"]}
    dynamic_only_c = sc_ids == m4_norm and not sc["fallback_flag"]
    check("static-missing-arm-C", "M3 unavailable: Arm C (fallback off) behaviour",
          True, f"selected {len(sc_ids)} ({'exactly M4' if dynamic_only_c else 'not just M4'}), "
          f"fallback_flag {sc['fallback_flag']}, completeness {sc['analysis_completeness']}. "
          + ("Arm C uses the M4 selection alone and labels it partial. With a partial M4 input this is an "
             "incomplete dynamic-only selection; Arm C must not be used for execution in that case."
             if dynamic_only_c else ""), kind="finding")
    sd_ids = {t["test_id"] for t in sd["selected_tests"]}
    check("static-missing-arm-D", "M3 unavailable: Arm D widens instead of running dynamic-only",
          sd["fallback_flag"] and m4_norm <= sd_ids and sd["analysis_completeness"] == "partial",
          f"fallback tier {sd['fallback_tier']}, selected {len(sd_ids)} (M4 {len(m4_norm)} all included)")

    mc = load(R / "commit-mismatch-arm-C/hybrid_results.json")
    md = load(R / "commit-mismatch-arm-D/hybrid_results.json")
    other = text(R / "inputs/static_other_pair.fix").strip()
    check("commit-mismatch-not-combined", f"Different pair ({other} static): results are never combined",
          "Commit validation failed" in text(R / "commit-mismatch-arm-C/hybrid.log")
          and mc["m4_tests_count"] == 0 and mc["static_tests_count"] == 0,
          f"Arm C selected {mc['selected_tests_count']}; Arm D fallback {md['fallback_tier']}, "
          f"selected {md['selected_tests_count']}")
    check("commit-mismatch-arm-C-empty", "Commit mismatch under Arm C",
          True, f"Arm C returns {mc['selected_tests_count']} tests (no fallback). Arm D returns "
          f"{md['selected_tests_count']} via {md['fallback_tier']}, not necessarily the full suite.",
          kind="finding")

    pilot = load(R / "inputs/m4_results_partial_pilot.json")
    pilot_norm = {normalize_test_id(t["test_id"]) for t in pilot["selected_tests"]}
    pc = load(R / "partial-m4-static-missing-arm-C/hybrid_results.json")
    pd = load(R / "partial-m4-static-missing-arm-D/hybrid_results.json")
    pc_ids = {t["test_id"] for t in pc["selected_tests"]}
    pd_ids = {t["test_id"] for t in pd["selected_tests"]}
    check("partial-m4-static-missing-arm-C",
          "M4 partial and M3 unavailable: Arm C (fallback off)",
          True, f"M4 pilot input status {pilot['selection_status']}, {len(pilot_norm)} tests. Arm C selected "
          f"{len(pc_ids)} ({'exactly the partial M4 set' if pc_ids == pilot_norm else 'not just M4'}), fallback_flag "
          f"{pc['fallback_flag']}, completeness {pc['analysis_completeness']}: {pc['completeness_reason']}. "
          + ("This is the risk the leader named: an incomplete dynamic-only selection. It is labelled partial, "
             "not hidden, but Arm C applies no widening." if pc_ids == pilot_norm and not pc["fallback_flag"] else ""),
          kind="finding")
    check("partial-m4-static-missing-arm-D",
          "M4 partial and M3 unavailable: Arm D does not run the incomplete dynamic-only selection",
          pd["fallback_flag"] and pilot_norm <= pd_ids and len(pd_ids) > len(pilot_norm)
          and pd["analysis_completeness"] == "partial",
          f"fallback tier {pd['fallback_tier']}, selected {len(pd_ids)} (partial M4 {len(pilot_norm)} all included), "
          f"completeness {pd['analysis_completeness']}")
    check("m4-partial-status-preserved", "A partial M4 status reaches the Hybrid output",
          "M4 selection status is 'partial'" in (pc["completeness_reason"] or "")
          and "M4 selection status is 'partial'" in (pd["completeness_reason"] or ""),
          f"Arm C: {pc['completeness_reason']}")

    failed = [c for c in checks if c["result"] == "FAIL"]
    summary = {"results": str(R.name), "base_commit": m4["base_commit"], "head_commit": m4["head_commit"],
               "m4_selection_status": m4["selection_status"],
               "passed": sum(c["result"] == "PASS" for c in checks), "failed": len(failed),
               "findings": sum(c["result"] == "FINDING" for c in checks), "checks": checks}
    (R / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for c in checks:
        print(f"{c['result']:8} {c['id']}: {c['detail']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
