#!/usr/bin/env python3
"""Explain how many selected IDs are 'present in the historical suite' under different matching rules.

  python stage_d_id_diagnostic.py --cases artifacts\\cases --case 42047e10 [--selector coverage]

Use it when a count from stage_d_reconcile.py differs from someone else's count. It prints the count under each rule, so the rule that
reproduces the other number is visible, and samples of absent / class-based IDs.
Rules:  exact (the reconciler's rule) | passed-only | in both bug and fixed XML | ignoring the class segment | function-style IDs only (no class)
"""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage_d_reconcile import nodeid  # noqa: E402


def read(path):
    out = {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if n:
            out[n] = "failed" if (tc.find("failure") is not None or tc.find("error") is not None) else ("skipped" if tc.find("skipped") is not None else "passed")
    return out


def drop_class(t):
    p = t.split("::")
    return p[0] + "::" + p[-1] if len(p) > 2 else t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--selector", default="coverage", choices=["path", "coverage", "static"])
    ap.add_argument("--target", type=int, default=None, help="a count to explain (for example 292); prints the rules that produce it")
    ap.add_argument("--out-csv", default=None, help="write one row per selected ID with the result of every rule")
    a = ap.parse_args()
    with open(os.path.join(a.cases, f"d_{a.case}.sel.json"), encoding="utf-8") as fh:
        sel = set(json.load(fh)[a.selector])
    bug, fixed = read(os.path.join(a.cases, f"{a.case}.bug.xml")), read(os.path.join(a.cases, f"{a.case}.fixed.xml"))
    classy = {t for t in sel if t.split("::")[1:-1]}
    funcs = sel - classy
    rows = [("selected IDs (total)", len(sel)),
            ("present in buggy-run XML (exact)  <- reconciler rule", len(sel & set(bug))),
            ("present in fixed-run XML (exact)", len(sel & set(fixed))),
            ("present in BOTH XMLs", len(sel & set(bug) & set(fixed))),
            ("present and PASSED in buggy XML", len({t for t in sel & set(bug) if bug[t] == "passed"})),
            ("present when the class segment is ignored", len({drop_class(t) for t in sel} & {drop_class(t) for t in bug})),
            ("function-style IDs only (no class): selected", len(funcs)),
            ("function-style IDs only: present", len(funcs & set(bug))),
            ("class-based IDs: selected", len(classy)),
            ("class-based IDs: present", len(classy & set(bug)))]
    print(f"case {a.case}, selector {a.selector}: reference suite = {len(bug)} IDs (buggy XML), {len(fixed)} (fixed XML)")
    for k, v in rows:
        print(f"  {v:6d}  {k}")
    if a.target is not None:
        hit = [k for k, v in rows if v == a.target]
        print(f"rules that give {a.target}:", hit or "none of these rules; ask how the other count was computed")
    if a.out_csv:
        import csv
        with open(a.out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["selected_id", "has_class_segment", "in_buggy_xml", "in_fixed_xml", "buggy_outcome", "fixed_outcome", "present_if_class_ignored"])
            dc = {drop_class(t) for t in bug}
            for t in sorted(sel):
                w.writerow([t, "yes" if t in classy else "no", "yes" if t in bug else "no", "yes" if t in fixed else "no", bug.get(t, "absent"), fixed.get(t, "absent"), "yes" if drop_class(t) in dc else "no"])
        print("wrote", a.out_csv)
    absent = sorted(sel - set(bug))
    print("sample absent IDs:", *absent[:6], sep="\n   ")
    print("sample present class-based IDs:", *sorted(classy & set(bug))[:4], sep="\n   ")


if __name__ == "__main__":
    main()
