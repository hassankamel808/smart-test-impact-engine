#!/usr/bin/env python3
"""Turn the Stage D case files into stie-eval-input/1.0.0 so that stie_metrics.py can compute a PILOT metric table.

  python stage_d_to_eval_input.py --cases artifacts\\cases --out eval_input_stage_d_pilot.json

Arms are the Stage D selectors (path, coverage, static), all 'shadow'; they are NOT the experiment's arms A-D.
Reference suite and outcomes come from each case's <sha>.bug.xml; labels from d_<sha>.json; selected IDs from d_<sha>.sel.json.
Execution time of a selected set is ESTIMATED as the sum of the per-test times in the buggy-run XML (execution_source says so);
analysis, setup and coverage-collection times were not measured per case, so end-to-end speedup stays N/A.
"""
import argparse
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from stage_d_reconcile import nodeid  # noqa: E402


def read(path):
    out, t = {}, {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if n:
            out[n] = "failed" if (tc.find("failure") is not None or tc.find("error") is not None) else ("skipped" if tc.find("skipped") is not None else "passed")
            t[n] = float(tc.get("time") or 0)
    return out, t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    revs = []
    for p in sorted(glob.glob(os.path.join(a.cases, "d_*.json"))):
        if p.endswith(".sel.json"):
            continue
        sha = re.match(r"d_(.+)\.json$", os.path.basename(p)).group(1)
        with open(p, encoding="utf-8") as fh:
            case = json.load(fh)
        with open(os.path.join(a.cases, f"d_{sha}.sel.json"), encoding="utf-8") as fh:
            sel = json.load(fh)
        outcomes, times = read(os.path.join(a.cases, f"{sha}.bug.xml"))
        arms = {}
        for name in ("path", "coverage", "static"):
            chosen = [t for t in sel.get(name, []) if t in outcomes]
            arms[name] = {"complete": True, "mode": "shadow", "selected": sel.get(name, []), "analysis_s": None, "setup_s": None,
                          "coverage_collection_s": None, "coverage_export_s": None, "fallback_enabled": False,
                          "execution_s": round(sum(times[t] for t in chosen), 3), "execution_source": "estimated_from_per_test_times_in_reference_run"}
        revs.append({"revision_id": f"stage_d_{sha}", "base_sha": None, "head_sha": sha, "changed_source": case.get("changed", []),
                     "reference": {"complete": True, "tests": outcomes, "full_suite_s": round(sum(times.values()), 3), "full_suite_with_coverage_s": None},
                     "labels": case.get("labels", []), "unstable_in_universe": None, "arms": arms})
    data = {"schema": "stie-eval-input/1.0.0",
            "provenance": {"kind": "PILOT (Stage D), not the A-D experiment",
                           "notes": ["arms are path/coverage/static selectors, all shadow", "footprints come from the pinned commit, not each fix's parent revision",
                                     "reference suite = test IDs in each case's buggy-run XML (Windows, Python 3.15.2)",
                                     "execution time is estimated from per-test times; analysis/setup/coverage times are not available",
                                     "all labels are in tests/test_format.py; do not generalise"]},
            "revisions": revs}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    print(f"{len(revs)} cases -> {a.out}")


if __name__ == "__main__":
    main()
