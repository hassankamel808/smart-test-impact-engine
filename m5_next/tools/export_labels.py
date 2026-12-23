#!/usr/bin/env python3
"""Export the fault-revealing labels M5 holds today, in long format, for M4's shared data inventory.

  python export_labels.py --cases artifacts\\cases --out-dir labels_for_m4 [--repo .] [--inventory <M4 inventory or mapping csv>]
         [--fix-shas fix_shas.csv] [--bugsinpy-status m5_submission_v1\\C_bugsinpy\\corrected\\bugsinpy_trigger_status.csv]

Writes m5_labels_pilot.csv (Stage D pilot, Windows, one replay per case: NOT canonical) and m5_labels_bugsinpy.csv (separate benchmark).
A label belongs to a (revision, test) pair, so it cannot be one column on a one-revision inventory: this table is keyed by revision_id + test_id.
"""
import argparse
import csv
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage_d_reconcile import read_outcomes  # noqa: E402


def git(repo, *args):
    try:
        return subprocess.check_output(["git", "-C", repo, *args], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:  # noqa: BLE001
        return ""


def ids_from(path):
    out = set()
    if path and os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("test_id"):
                    out.add(r["test_id"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--repo", default=".")
    ap.add_argument("--inventory", default=None)
    ap.add_argument("--fix-shas", default=None)
    ap.add_argument("--bugsinpy-status", default=None)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    inv = ids_from(a.inventory)
    m4_heads = {}
    if a.fix_shas and os.path.exists(a.fix_shas):
        with open(a.fix_shas, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                m4_heads[r.get("fix_sha", "")] = r.get("fix_id", "")
    rows = []
    for p in sorted(glob.glob(os.path.join(a.cases, "d_*.json"))):
        if p.endswith(".sel.json"):
            continue
        sha = re.match(r"d_(.+)\.json$", os.path.basename(p)).group(1)
        with open(p, encoding="utf-8") as fh:
            case = json.load(fh)
        full = git(a.repo, "rev-parse", sha) or sha
        parent = git(a.repo, "rev-parse", sha + "^")
        bug = read_outcomes(os.path.join(a.cases, f"{sha}.bug.xml"))
        fixed = read_outcomes(os.path.join(a.cases, f"{sha}.fixed.xml"))
        m4 = next((v for k, v in m4_heads.items() if k and k.startswith(sha[:8])), "")
        for t in case.get("labels", []):
            rows.append({"revision_id": f"stage_d_{sha}", "head_sha": full, "base_sha": parent, "test_id": t, "fault_revealing_label": "yes",
                         "label_status": "pilot_single_replay_not_repeated", "repeats": 1,
                         "label_method": "reverse-fix replay: head tests on the tree with src/ reverted fail, on the head tree pass (full suite)",
                         "environment": "Windows, Python 3.15.2 (not the canonical image)", "buggy_outcome": bug.get(t, "absent"), "fixed_outcome": fixed.get(t, "absent"),
                         "evidence_files": f"{sha}.bug.xml;{sha}.fixed.xml;{sha}.patch;d_{sha}.json",
                         "in_m4_inventory": ("yes" if t in inv else "no") if inv else "not checked",
                         "in_m4_revision_set": m4 or "no", "source": "M5 Stage D pilot"})
    fields = ["revision_id", "head_sha", "base_sha", "test_id", "fault_revealing_label", "label_status", "repeats", "label_method", "environment", "buggy_outcome",
              "fixed_outcome", "evidence_files", "in_m4_inventory", "in_m4_revision_set", "source"]
    with open(os.path.join(a.out_dir, "m5_labels_pilot.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    nb = 0
    if a.bugsinpy_status and os.path.exists(a.bugsinpy_status):
        with open(a.bugsinpy_status, encoding="utf-8-sig", newline="") as fh, open(os.path.join(a.out_dir, "m5_labels_bugsinpy.csv"), "w", newline="", encoding="utf-8") as fo:
            w = csv.writer(fo)
            w.writerow(["benchmark", "bug_id", "test_id", "fault_revealing_label", "label_status", "environment", "in_m4_inventory", "source"])
            for r in csv.DictReader(fh):
                if r["trigger_status"] == "valid_reproduction":
                    w.writerow(["bugsinpy-black", r["bug_id"], r["trigger_test_id"], "yes", "supplementary_separate_protocol",
                                "older Black, Python 3.8.3, harness workaround (_black_version.py)", "no (older suites)", "M5 BugsInPy pilot"])
                    nb += 1
    inn = sum(1 for r in rows if r["in_m4_inventory"] == "yes")
    print(f"pilot labels: {len(rows)} (in M4 inventory: {inn}); BugsInPy labels: {nb} -> {a.out_dir}")


if __name__ == "__main__":
    main()
