#!/usr/bin/env python3
"""Add the evidence a selector had to each missed pair, and a SUGGESTED category (never final), for the joint review with M3.

  python miss_evidence_pack.py --misses misses_prefill.csv --mapping canonical-mapping-status.csv --fix-shas fix_shas.csv --out miss_review_prefilled.csv

Reads misses_prefill.csv (from stie_metrics.py) and M4's per-test mapping. For each miss it fills: whether the test is in the snapshot inventory,
its mapping status, footprint files, whether a changed production file is in the footprint, and a suggested category.
`cause_category` stays EMPTY for the two reviewers; `suggested_category` is only a starting point.
"""
import argparse
import csv


def rd(p):
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def suggest(m, changed):
    if m is None:
        return "stale_snapshot", "test is not in the snapshot inventory (new at head, or renamed)"
    if m["mapping_status"] != "mapped":
        return "missing_or_incomplete_footprint", f"no trusted footprint: {m.get('fallback_reason', '')}"
    files = [f for f in (m["covered_files"] or "").split("|") if f]
    if changed and not any(f in files for f in changed):
        if "/test_blackd.py" in m["test_id"] and not any(f.startswith(("src/black/", "src/blib2to3/")) for f in files):
            return "dynamic_behavior", "blackd test: footprint only in src/blackd (black runs in a process pool)"
        return "unmapped_change", "footprint does not contain any changed production file"
    return "other_or_unknown", "footprint contains a changed file but the test was not selected: check the selector rule and fallback"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--misses", required=True)
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--fix-shas", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    mapping = {r["test_id"]: r for r in rd(a.mapping)}
    fixes = {}
    for r in rd(a.fix_shas):
        for key in (r.get("fix_sha", ""), r.get("fix_id", ""), r.get("fix_sha", "")[:8]):
            if key:
                fixes[key] = [x for x in (r.get("production_files") or "").replace(";", "|").split("|") if x]
    rows = [r for r in rd(a.misses) if r.get("test_id")]
    out = []
    for r in rows:
        changed = next((v for k, v in fixes.items() if k and (r["head_sha"] or "").startswith(k[:8])), None) or fixes.get(r["revision_id"]) or \
                  [x for x in (r.get("changed_source") or "").split(";") if x]
        m = mapping.get(r["test_id"])
        cat, why = suggest(m, changed)
        r = dict(r)
        r["in_snapshot_inventory"] = "yes" if m else "no"
        r["mapping_status"] = m["mapping_status"] if m else "not in snapshot"
        r["footprint_files"] = (m["covered_files"] if m else "")[:200]
        r["changed_production_files"] = ";".join(changed)
        r["suggested_category"] = cat
        r["suggestion_reason"] = why
        out.append(r)
    keys = []
    for r in out:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys or ["empty"])
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} misses prefilled -> {a.out} (cause_category left empty for the reviewers)")


if __name__ == "__main__":
    main()
