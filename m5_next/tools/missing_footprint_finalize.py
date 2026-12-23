#!/usr/bin/env python3
"""Add the conservative selection policy to the missing-footprint classification.

  python missing_footprint_finalize.py --csv artifacts\\missing_footprint\\missing_footprint_tests.csv --out missing_footprint_classification_final.csv

Policy (missing coverage is NEVER evidence that a test is safe to skip):
  R1  mapped once the scope is widened to all of src         -> select by coverage (after the leader approves the scope)
      EXCEPT tests/test_blackd.py: blackd runs black in a process pool, so coverage cannot see the black code -> always_run until a static rule exists
  R2  child-process test                                      -> always_run
  R3  tests code outside src (GitHub Action scripts)          -> always_run until a path rule for action/ is approved
  R4  unexplained                                             -> always_run, status unresolved
  S0  skipped in this environment                             -> excluded_here (re-check in the canonical environment)
  F0  failed                                                  -> investigate
"""
import argparse
import csv
import collections

BLACKD_NOTE = ("blackd formats through loop.run_in_executor with a ProcessPoolExecutor (src/blackd/__init__.py lines 122-123 and 231-232), so black-package lines run "
               "in worker processes and are invisible to per-test coverage; a change in src/black would not select these tests")
POLICY = {
    "R1": ("select_by_coverage_after_scope_widened", "resolved", "footprint appears when blackd/blib2to3 are measured; needs leader approval of the scope"),
    "R2": ("always_run", "resolved_as_unmappable", "production code runs in a child process; per-test contexts cannot see it"),
    "R3": ("always_run", "resolved_pending_path_rule", "exercises action/ scripts outside src; map by path rule only if the leader approves"),
    "R4": ("always_run", "UNRESOLVED", "cause not established; do not skip"),
    "R5": ("always_run", "UNRESOLVED", "async server test without footprint even when widened; cause unconfirmed"),
    "S0": ("excluded_here", "environment_dependent", "skipped in this run; re-check in the canonical environment"),
    "F0": ("investigate", "UNRESOLVED", "failed in the serial run"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.csv, encoding="utf-8-sig")))
    for r in rows:
        pol, st, why = POLICY.get(r["reason"], ("always_run", "UNRESOLVED", "unknown reason code"))
        if r["reason"] == "R1" and r.get("test_file", "").replace("\\", "/").endswith("tests/test_blackd.py"):
            pol, st, why = "always_run_until_static_rule", "resolved_cause_confirmed", BLACKD_NOTE
        r.update({"policy": pol, "status": st, "policy_reason": why})
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    base = a.out[:-4] if a.out.endswith(".csv") else a.out
    always = [r for r in rows if r["policy"].startswith("always_run")]
    skipped = [r for r in rows if r["reason"] == "S0"]
    for name, sub in ((base + "_always_run_list.csv", always), (base + "_skipped_excluded_list.csv", skipped)):
        with open(name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(sub)
    print(f"always-run list: {len(always)} tests -> {base}_always_run_list.csv;  skipped (kept separate): {len(skipped)} -> {base}_skipped_excluded_list.csv")
    c = collections.Counter((r["policy"], r["status"]) for r in rows)
    for (p, s), n in sorted(c.items()):
        print(f"{n:4d}  {p:42s} {s}")


if __name__ == "__main__":
    main()
