#!/usr/bin/env python3
"""Reconcile Stage D selector outputs with the REAL reference test universe of each case.

  python stage_d_reconcile.py --cases artifacts\\cases --collected artifacts\\collected.txt --out stage_d_recon ^
        [--fix-shas fix_shas.csv] [--repo .] [--pinned-sha 0aa7ce6926f097d06e348edf89937d3f770b37f1]

For every case <sha> it reads (never modifies):  d_<sha>.json (changed files, labels), d_<sha>.sel.json (selector outputs),
<sha>.fixed.xml and <sha>.bug.xml (JUnit from the replay).  The reference universe of a case is the set of test IDs that
actually exist in that case's buggy-run XML.  A selected ID that is absent from it is NOT counted as a selected test.

Writes: stage_d_reconciliation.csv        one row per case (universe sizes, labels, provenance)
        stage_d_selector_detail.csv       one row per case x selector (selection counts, ratios, recall)
        absent_ids/<sha>_<selector>_absent.txt   every selected ID missing from the reference suite, with the reason
"""
import argparse
import csv
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

VERSION = "1.1.0"
SELECTORS = ("path", "coverage", "static")
OUTCOME_SEVERITY = {"error": 4, "failed": 3, "passed": 2, "skipped": 1}


def nodeid(tc):
    parts = tc.get("classname", "").split(".")
    i = next((k for k, p in enumerate(parts) if p.startswith("test_")), None)
    if i is None:
        return None
    return "::".join(["/".join(parts[: i + 1]) + ".py"] + parts[i + 1:] + [tc.get("name")])


def classify_testcase(tc):
    """Distinguish JUnit <error> (setup/teardown/collection) from <failure> (assertion/body)."""
    if tc.find("error") is not None:
        return "error"
    if tc.find("failure") is not None:
        return "failed"
    if tc.find("skipped") is not None:
        return "skipped"
    return "passed"


def read_outcomes(path):
    """Return outcomes dict preserving error vs failed; worst outcome wins on duplicate IDs."""
    out = {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if not n:
            continue
        outcome = classify_testcase(tc)
        if n not in out or OUTCOME_SEVERITY[outcome] > OUTCOME_SEVERITY[out[n]]:
            out[n] = outcome
    return out


def read_xml(path):
    """-> (set of all test IDs, set of failing/erroring IDs, set of skipped IDs, number of testcases without a usable ID)"""
    allt, fail, skip, unusable = set(), set(), set(), 0
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if n is None:
            unusable += 1
            continue
        allt.add(n)
        outcome = classify_testcase(tc)
        if outcome in ("failed", "error"):
            fail.add(n)
        elif outcome == "skipped":
            skip.add(n)
    return allt, fail, skip, unusable


def absent_reason(tid, ref, ref_files, ref_base):
    f = tid.split("::")[0]
    if f not in ref_files:
        return "test_file_not_in_reference"
    if tid.split("[")[0] not in ref_base:
        return "test_function_not_in_reference"
    return "parameter_id_not_in_reference"


def git_parent(repo, sha):
    try:
        return subprocess.check_output(["git", "-C", repo, "rev-parse", sha + "^"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:  # noqa: BLE001
        return ""


def load_fix_shas(path):
    m = {}
    if not path:
        return m
    for row in csv.DictReader(open(path, encoding="utf-8-sig")):
        low = {k.lower(): v for k, v in row.items()}
        par = next((v for k, v in low.items() if "parent" in k), "")
        sha = next((v for k, v in low.items() if ("sha" in k or "commit" in k) and "parent" not in k), "")
        if sha:
            m[sha] = par
    return m


def ratio(a, b):
    return "N/A" if not b else round(a / b, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--collected", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fix-shas", default=None)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--pinned-sha", default="0aa7ce6926f097d06e348edf89937d3f770b37f1")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "absent_ids"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "reference_tests"), exist_ok=True)
    pinned = {l.strip() for l in open(a.collected, encoding="utf-8-sig") if "::" in l}
    fixmap = load_fix_shas(a.fix_shas)
    shas = sorted(re.match(r"d_(.+)\.json$", os.path.basename(p)).group(1) for p in glob.glob(os.path.join(a.cases, "d_*.json"))
                  if not p.endswith(".sel.json"))
    case_rows, det_rows = [], []
    for sha in shas:
        case = json.load(open(os.path.join(a.cases, f"d_{sha}.json"), encoding="utf-8"))
        sel = json.load(open(os.path.join(a.cases, f"d_{sha}.sel.json"), encoding="utf-8"))
        bug_all, bug_fail, bug_skip, bug_unusable = read_xml(os.path.join(a.cases, f"{sha}.bug.xml"))
        fix_all, fix_fail, _, _ = read_xml(os.path.join(a.cases, f"{sha}.fixed.xml"))
        ref = bug_all
        labels = set(case.get("labels", []))
        ob, of = read_outcomes(os.path.join(a.cases, f"{sha}.bug.xml")), read_outcomes(os.path.join(a.cases, f"{sha}.fixed.xml"))
        with open(os.path.join(a.out, "reference_tests", f"{sha}_reference_tests.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["test_id", "buggy_outcome", "fixed_outcome", "is_label", "in_pinned_universe"])
            for t in sorted(set(ob) | set(of)):
                w.writerow([t, ob.get(t, "absent"), of.get(t, "absent"), "yes" if t in labels else "", "yes" if t in pinned else "no"])
        xml_labels = bug_fail - fix_fail
        ref_files = {t.split("::")[0] for t in ref}
        ref_base = {t.split("[")[0] for t in ref}
        parent_git = git_parent(a.repo, sha)
        parent_csv = next((v for k, v in fixmap.items() if k.startswith(sha) or sha.startswith(k)), "")
        case_rows.append({
            "case": sha, "changed_source": ";".join(case.get("changed", [])),
            "reference_tests_buggy_xml": len(bug_all), "reference_tests_fixed_xml": len(fix_all),
            "in_buggy_not_fixed": len(bug_all - fix_all), "in_fixed_not_buggy": len(fix_all - bug_all),
            "xml_testcases_without_usable_id": bug_unusable,
            "pinned_universe_size": len(pinned), "reference_ids_not_in_pinned_universe": len(ref - pinned),
            "labels_in_case_json": len(labels), "labels_recomputed_from_xml": len(xml_labels),
            "labels_match_xml": "yes" if labels == xml_labels else "NO",
            "labels_in_reference": len(labels & ref), "labels_in_pinned_universe": len(labels & pinned),
            "label_ids": ";".join(sorted(labels)),
            "label_method": "reverse-fix replay: fails on buggy tree, passes on fixed tree (full suite)",
            "footprint_commit": a.pinned_sha, "case_commit": sha,
            "parent_sha_from_git": parent_git, "parent_sha_from_fix_shas_csv": parent_csv,
            "parent_sha_agrees": ("n/a" if not parent_csv else ("git_unavailable" if not parent_git else
                                  ("yes" if parent_git.startswith(parent_csv[:8]) or parent_csv.startswith(parent_git[:8]) else "NO"))),
            "coverage_footprint_taken_at": "pinned commit (not the fix's parent)", "parent_revision_replay": "no",
            "selectors_computed_by": "M5 pilot scripts on a Windows machine (path = name rule, coverage = M5's own --cov=black footprint, static = explicit-import closure); NOT M4's baselines",
            "environment": "Windows, Python 3.15.2 (not the canonical image)",
        })
        for s in SELECTORS:
            chosen = set(sel.get(s, []))
            inref, absent = chosen & ref, chosen - ref
            hits_ref = labels & inref
            det_rows.append({
                "case": sha, "selector": s, "selected_total": len(chosen), "selected_in_reference": len(inref),
                "selected_absent_from_reference": len(absent),
                "selection_ratio_vs_pinned_universe": ratio(len(chosen), len(pinned)),
                "selection_ratio_vs_reference": ratio(len(inref), len(ref)),
                "reduction_vs_reference": ("N/A" if not ref else round(1 - len(inref) / len(ref), 4)),
                "labels": len(labels), "labels_selected_in_reference": len(hits_ref),
                "recall_vs_reference": ("N/A" if not labels else f"{len(hits_ref)}/{len(labels)}"),
                "recall_as_originally_computed": ("N/A" if not labels else f"{len(labels & chosen)}/{len(labels)}"),
                "precision_vs_reference": ratio(len(hits_ref), len(inref)),
                "missed_labels": ";".join(sorted(labels - inref)),
            })
            with open(os.path.join(a.out, "absent_ids", f"{sha}_{s}_absent.txt"), "w", encoding="utf-8") as fh:
                for t in sorted(absent):
                    fh.write(f"{t}\t{absent_reason(t, ref, ref_files, ref_base)}\n")

    def write(name, rows):
        with open(os.path.join(a.out, name), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["empty"])
            w.writeheader()
            w.writerows(rows)
    write("stage_d_reconciliation.csv", case_rows)
    write("stage_d_selector_detail.csv", det_rows)
    with open(os.path.join(a.out, "PROVENANCE.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"script: stage_d_reconcile.py {VERSION}\ncommand: python stage_d_reconcile.py {' '.join(sys.argv[1:])}\n"
                 f"generated: {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}\n"
                 f"cases: {', '.join(shas)}\npinned universe: {len(pinned)} IDs from {a.collected}\n"
                 "reference universe = test IDs present in each case's <sha>.bug.xml\n"
                 "selectors: computed by M5's pilot scripts from M5's own Windows coverage run; they are not M4's baselines and not the A-D arms\n")
    print(f"{len(shas)} cases reconciled -> {a.out}")
    for r in det_rows:
        if r["selector"] == "coverage":
            print(f"  {r['case']}: coverage selected {r['selected_total']}, in reference {r['selected_in_reference']}, "
                  f"absent {r['selected_absent_from_reference']}, recall {r['recall_vs_reference']}, "
                  f"ratio vs reference {r['selection_ratio_vs_reference']}")


if __name__ == "__main__":
    main()
