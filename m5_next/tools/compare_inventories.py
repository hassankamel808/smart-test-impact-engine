#!/usr/bin/env python3
"""Compare two test-ID lists (e.g. your Windows collected.txt vs M2's expected_tests.txt).

  python compare_inventories.py --a artifacts\\collected.txt --b stie-team\\m2-execution\\artifacts\\inventory\\expected_tests.txt --out inventory_diff.md
Only lines containing '::' are test IDs. Reports counts, IDs only in A / only in B, and the same IDs after lower-casing and
path-separator normalisation (to spot pure formatting differences).
"""
import argparse


def load(p):
    return {l.strip() for l in open(p, encoding="utf-8-sig") if "::" in l}


def norm(t):
    return t.replace("\\", "/").lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--a-label", default="A")
    ap.add_argument("--b-label", default="B")
    x = ap.parse_args()
    A, B = load(x.a), load(x.b)
    oa, ob = sorted(A - B), sorted(B - A)
    fmt_only = {t for t in oa if norm(t) in {norm(u) for u in ob}}
    md = [f"# Inventory comparison: {x.a_label} vs {x.b_label}", "", f"- {x.a_label}: {len(A)} IDs (`{x.a}`)", f"- {x.b_label}: {len(B)} IDs (`{x.b}`)",
          f"- In both: **{len(A & B)}**; only in {x.a_label}: **{len(oa)}**; only in {x.b_label}: **{len(ob)}**",
          f"- Differences that disappear after lower-casing and path-separator normalisation: {len(fmt_only)}", ""]
    for name, lst in ((x.a_label, oa), (x.b_label, ob)):
        md += [f"## Only in {name}", ""] + ([f"- `{t}`" for t in lst[:200]] or ["- none"])
        if len(lst) > 200:
            md.append(f"- ... {len(lst) - 200} more")
        md.append("")
    open(x.out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:8]))


if __name__ == "__main__":
    main()
