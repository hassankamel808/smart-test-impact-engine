#!/usr/bin/env python3
"""Turn the Stage D case files into stie-eval-input/1.1.0 so that stie_metrics.py can compute a PILOT metric table.

  python stage_d_to_eval_input.py --cases artifacts\\cases --out eval_input_stage_d_pilot.json

Arms are the Stage D selectors (path, coverage, static), all 'shadow'; they are NOT the experiment's arms A-D.
Reference suite and outcomes come from each case's <sha>.bug.xml; labels from d_<sha>.json; selected IDs from d_<sha>.sel.json.

Fixes in 1.1.0:
 * JUnit <error> is preserved as "error" and <failure> as "failed" (never collapsed).
 * Duplicate node IDs inside XML are explicitly detected and recorded (worst outcome wins:
   error > failed > passed > skipped).
 * Per-test durations (test_durations_s) are exported so duration-weighted reduction can be computed.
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

OUTCOME_SEVERITY = {"error": 4, "failed": 3, "passed": 2, "skipped": 1}


def classify_testcase(tc):
    """Map JUnit testcase element to distinct outcome: error | failed | skipped | passed."""
    if tc.find("error") is not None:
        return "error"
    if tc.find("failure") is not None:
        return "failed"
    if tc.find("skipped") is not None:
        return "skipped"
    return "passed"


def read(path):
    """Read JUnit XML -> (outcomes dict, durations dict, sorted duplicate node IDs list)."""
    out, t, dup_ids = {}, {}, set()
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if not n:
            continue
        outcome = classify_testcase(tc)
        dur = float(tc.get("time") or 0)
        if n in out:
            dup_ids.add(n)
            # Keep worst outcome rather than silently overwriting with a weaker result
            if OUTCOME_SEVERITY[outcome] > OUTCOME_SEVERITY[out[n]]:
                out[n] = outcome
            t[n] = max(t[n], dur)
        else:
            out[n] = outcome
            t[n] = dur
    return out, t, sorted(dup_ids)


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
        outcomes, times, dup_ids = read(os.path.join(a.cases, f"{sha}.bug.xml"))
        arms = {}
        for name in ("path", "coverage", "static"):
            chosen = {t for t in sel.get(name, []) if t in outcomes}
            arms[name] = {
                "complete": True,
                "mode": "shadow",
                "selected": sel.get(name, []),
                "analysis_s": None,
                "setup_s": None,
                "coverage_collection_s": None,
                "coverage_export_s": None,
                "storage_bytes": None,
                "db_size_bytes": None,
                "rerun_cost_s": None,
                "worker_seconds": None,
                "fallback_enabled": False,
                "execution_s": round(sum(times[t] for t in chosen), 3),
                "execution_source": "estimated_from_per_test_times_in_reference_run",
            }
        revs.append({
            "revision_id": f"stage_d_{sha}",
            "base_sha": None,
            "head_sha": sha,
            "changed_source": case.get("changed", []),
            "reference": {
                "complete": True,
                "tests": outcomes,
                "test_durations_s": times,
                "duplicate_test_ids": dup_ids,
                "full_suite_s": round(sum(times.values()), 3),
                "full_suite_with_coverage_s": None,
            },
            "labels": case.get("labels", []),
            "unstable_in_universe": None,
            "arms": arms,
        })
    data = {
        "schema": "stie-eval-input/1.1.0",
        "provenance": {
            "kind": "PILOT (Stage D), not the A-D experiment",
            "notes": [
                "arms are path/coverage/static selectors, all shadow",
                "footprints come from the pinned commit, not each fix's parent revision",
                "reference suite = test IDs in each case's buggy-run XML (Windows, Python 3.15.2)",
                "JUnit <error> and <failure> are kept distinct (error vs failed); duplicate node IDs are logged",
                "execution time is estimated from per-test times; analysis/setup/coverage/storage/rerun times are not available",
                "all labels are from one-replay Windows pilot; NOT the canonical common-test oracle",
            ],
        },
        "revisions": revs,
    }
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    print(f"{len(revs)} cases -> {a.out}")


if __name__ == "__main__":
    main()
