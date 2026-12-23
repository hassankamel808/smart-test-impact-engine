#!/usr/bin/env python3
"""Cross-check M4's Stage D handoff (read-only) and write a findings report.

  python check_m4_handoff.py --handoff <folder with fix_shas.csv, selection-summary.csv, selected-tests-*.csv, snapshot-provenance.json>
         --mapping <canonical-mapping-status.csv> --inventory <M2 expected_tests.txt> --out m4_handoff_check.md
         [--stage-d-cases artifacts\\cases] [--windows-missing artifacts\\missing_footprint\\missing_footprint_tests.csv] [--csv-dir out_dir]

Checks: fix_shas.csv (SHAs well-formed), every selected ID is in the 786... inventory, counts per fix and selector match selection-summary.csv,
the fallback set, how many blackd tests are ever selected, overlap of M4's revisions with the Stage D cases, and (optionally) how the
earlier Windows missing-footprint classes compare with M4's canonical per-test mapping.
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

HEX40 = re.compile(r"^[0-9a-f]{40}$")


def rd(p):
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--handoff", required=True)
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage-d-cases", default=None)
    ap.add_argument("--stage-d-shas", nargs="*", default=[])
    ap.add_argument("--windows-missing", default=None)
    ap.add_argument("--csv-dir", default=None)
    a = ap.parse_args()
    H = lambda n: os.path.join(a.handoff, n)
    fixes, summ = rd(H("fix_shas.csv")), rd(H("selection-summary.csv"))
    path_sel, cov_sel = rd(H("selected-tests-path.csv")), rd(H("selected-tests-coveragepy.csv"))
    mapping = {r["test_id"]: r for r in rd(a.mapping)}
    with open(a.inventory, encoding="utf-8-sig") as fh:
        inv = {l.strip() for l in fh if "::" in l}
    with open(H("snapshot-provenance.json"), encoding="utf-8") as fh:
        prov = json.load(fh)
    md = ["# Check of M4's Stage D handoff", "", "Read-only cross-check. Nothing in M4's files was changed.", ""]
    problems = []

    # ---- 1. revisions
    cols = list(fixes[0].keys())
    md += ["## 1. Revisions (fix_shas.csv)", "", f"- Columns: {', '.join(cols)}", f"- Fixes: **{len(fixes)}**"]
    shacols = [c for c in cols if "sha" in c.lower()]
    bad = [(r.get("fix_id"), c) for r in fixes for c in shacols if r[c] and not all(HEX40.match(x) for x in re.split(r"[|;, ]+", r[c]) if x)]
    md.append("- SHA format: " + ("all 40-hex" if not bad else f"PROBLEM in {bad}"))
    problems += [f"malformed SHA {b}" for b in bad]
    heads = {}
    for r in fixes:
        h = next((r[c] for c in cols if c.lower() in ("fix_sha", "head_sha", "head_commit") and r[c]), "")
        heads[r.get("fix_id")] = h
    md += ["", "| fix | head SHA | parent SHA |", "|---|---|---|"]
    for r in fixes:
        p = next((r[c] for c in cols if "parent" in c.lower() or "base" in c.lower()), "")
        md.append(f"| {r.get('fix_id')} | `{heads[r.get('fix_id')][:12]}` | `{p[:12]}` |")
    snap = prov.get("commit_sha", "")
    md.append(f"\n- The only coverage snapshot is at `{snap[:12]}` (`{prov.get('snapshot_id', '')[:12]}`); scope {prov.get('scope', {}).get('approved_scope_after_filter')}; "
              f"Python {prov.get('environment', {}).get('python_version')}, pytest {prov.get('environment', {}).get('pytest_version')}; image `{prov.get('image_id', '')[:19]}...`")
    md.append(f"- Snapshot commit equals the head of: {[k for k, v in heads.items() if v == snap] or 'no revision'}. For every other revision the footprints are FUTURE data relative to the parent (not parent-revision results).")

    # ---- 2. Stage D overlap
    mine = list(a.stage_d_shas)
    if a.stage_d_cases:
        mine += [re.match(r"d_(.+)\.json$", os.path.basename(p)).group(1) for p in glob.glob(os.path.join(a.stage_d_cases, "d_*.json")) if not p.endswith(".sel.json")]
    if mine:
        both = {k: [m for m in mine if v.startswith(m) or m.startswith(v[:8])] for k, v in heads.items()}
        shared = {k: v for k, v in both.items() if v}
        md += ["", "## 2. Overlap with the Stage D cases", "", f"- Stage D cases (M5, Windows pilot): {len(mine)}: {', '.join(sorted(set(mine)))}",
               f"- M4 revisions: {len(heads)}. **In both: {len(shared)}** {shared or ''}",
               "- Consequence: a combined A to D evaluation needs ONE agreed revision set. At present the two sets overlap in that many revisions only."]

    # ---- 3. selections
    md += ["", "## 3. Selected IDs against the inventory and the summary", ""]
    md.append(f"- Inventory (M2 expected list): {len(inv)} IDs; M4 mapping: {len(mapping)} IDs; mapping IDs not in the inventory: {len(set(mapping) - inv)}; inventory IDs not in the mapping: {len(inv - set(mapping))}")
    groups = collections.defaultdict(set)
    for r in path_sel:
        groups[(r["fix_id"], r["selector"])].add(r["test_id"])
    for r in cov_sel:
        groups[(r["fix_id"], r["selector"])].add(r["test_id"])
    outside = sorted({t for g in groups.values() for t in g} - inv)
    md.append(f"- Selected IDs outside the inventory: **{len(outside)}**" + (f" e.g. {outside[:3]}" if outside else ""))
    problems += [f"{len(outside)} selected IDs outside inventory"] if outside else []
    md += ["", "| fix | selector | selected (file) | selected (summary) | match | blackd tests selected |", "|---|---|---|---|---|---|"]
    for r in summ:
        g = groups.get((r["fix_id"], r["selector"]))
        n = len(g) if g is not None else None
        ok = (str(n) == (r.get("selected_count") or "").strip()) if n is not None else "n/a"
        bd = sum(1 for t in (g or []) if "/test_blackd.py" in t) if g is not None else "n/a"
        md.append(f"| {r['fix_id']} | {r['selector']} | {n if n is not None else '-'} | {r.get('selected_count') or '-'} | {ok} | {bd} |")
        if ok is False:
            problems.append(f"count mismatch {r['fix_id']} {r['selector']}")
    cons = collections.defaultdict(set)
    only = collections.defaultdict(set)
    for r in cov_sel:
        (cons if r["selector"] == "coverage-conservative" else only if r["selector"] == "coverage-only" else collections.defaultdict(set))[r["fix_id"]].add(r["test_id"])
    extra = {f: sorted(cons[f] - only[f]) for f in cons}
    sets = {tuple(v) for v in extra.values()}
    md += ["", f"- Fallback tests added by `coverage-conservative`: {[len(v) for v in extra.values()]} per fix; identical for every fix: **{len(sets) == 1}**"]
    if extra:
        for t in next(iter(extra.values())):
            md.append(f"  - `{t}`: {mapping.get(t, {}).get('fallback_reason', '?')}")

    # ---- 4. blackd
    bd = [t for t in mapping if "/test_blackd.py" in t]
    withblack = [t for t in bd if any(f.startswith(("src/black/", "src/blib2to3/")) for f in (mapping[t]["covered_files"] or "").split("|"))]
    md += ["", "## 4. blackd tests and the black package", "",
           f"- blackd tests in the canonical mapping: **{len(bd)}**; with any `src/black` or `src/blib2to3` file in their footprint: **{len(withblack)}**; footprint only in `src/blackd`: {len(bd) - len(withblack)}",
           "- blackd formats through a process pool, so black code runs outside the test's coverage context.",
           f"- Selections that contain a blackd test, per fix (coverage-only): {{{', '.join(f'{k}: {sum(1 for t in v if chr(47)+'test_blackd.py' in t)}' for k, v in only.items())}}}",
           "- Risk: a fix in `src/black` that is revealed only by a blackd test would be missed by every file-level and function-level coverage selection. Not a miss yet: no blackd test is a known label."]

    # ---- 5. canonical mapping status
    st = collections.Counter(r["mapping_status"] for r in mapping.values())
    md += ["", "## 5. Canonical per-test mapping", "", f"- Status counts: {dict(st)}"]
    nm = [r for r in mapping.values() if r["mapping_status"] != "mapped"]
    md += [f"  - `{r['test_id'].split('::', 1)[1][:70]}` ({r['outcome']}): {r['fallback_reason']}" for r in nm]
    act = [r for t, r in mapping.items() if "/test_action.py" in t or "/test_github_action.py" in t]
    md.append(f"- Action tests mapped to `action/main.py`: {sum(1 for r in act if 'action/main.py' in (r['covered_files'] or ''))} of {len(act)}")

    # ---- 6. Windows classes against canonical
    if a.windows_missing and os.path.exists(a.windows_missing):
        rows = rd(a.windows_missing)
        out = []
        for r in rows:
            c = mapping.get(r["test_id"])
            out.append({"test_id": r["test_id"], "windows_outcome": r.get("outcome"), "windows_reason": r.get("reason"),
                        "canonical_status": c["mapping_status"] if c else "not in canonical inventory",
                        "canonical_outcome": c["outcome"] if c else "", "canonical_covered_files": (c["covered_files"] if c else "")[:120],
                        "canonical_fallback_reason": c["fallback_reason"] if c else ""})
        cnt = collections.Counter((o["windows_reason"], o["canonical_status"]) for o in out)
        md += ["", "## 6. Earlier Windows missing-footprint classes against the canonical mapping", "", "| Windows class | canonical status | tests |", "|---|---|---|"]
        md += [f"| {k[0]} | {k[1]} | {v} |" for k, v in sorted(cnt.items())]
        if a.csv_dir:
            os.makedirs(a.csv_dir, exist_ok=True)
            with open(os.path.join(a.csv_dir, "windows_vs_canonical_footprint.csv"), "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
                w.writeheader()
                w.writerows(out)

    md += ["", "## Problems found", ""] + ([f"- {p}" for p in problems] or ["- none in the checks above"])
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
