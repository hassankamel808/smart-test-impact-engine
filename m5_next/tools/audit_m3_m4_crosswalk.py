#!/usr/bin/env python3
"""Cross-interface audit of M4 (1bbf2cc) vs M3 (origin/m3_update): reason codes & changed symbols (H1).

Checks:
 1. All four new M4 reason values (CHANGED_TEST_FILE, CHANGED_TEST_DATA, NEW_TEST_AT_HEAD,
    FULL_SUITE_FALLBACK) + all other M4 reasons observed in dynamic-selection/fix-*.json
    against M3's parser (src/hybrid_selector.py) and all 20 M3 arm outputs.
 2. Symbol-level comparison of M3's changed_symbols.json vs M4's interim changed_functions
    (in dynamic-selection/fix-*.provenance.json) across all 5 fixes.
"""
import argparse
import collections
import csv
import datetime
import io
import json
import os
import re
import subprocess

VERSION = "1.1.0"
M4_NEW_REASONS = ("CHANGED_TEST_FILE", "CHANGED_TEST_DATA", "NEW_TEST_AT_HEAD", "FULL_SUITE_FALLBACK")


def git_rev(repo, ref):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", ref], text=True).strip()


def git_show(repo, ref, path):
    return subprocess.check_output(["git", "-C", repo, "show", f"{ref}:{path}"], stderr=subprocess.PIPE)


def extract_m3_symbols(cs_json):
    """Extract normalized production-scope (src/ or action/main.py) function/method symbols from M3 changed_symbols.json."""
    funcs, classes, mod_changed = set(), set(), set()
    for fobj in cs_json.get("files") or []:
        p = (fobj.get("path") or "").replace("\\", "/")
        if not (p.startswith("src/") or p == "action/main.py"):
            continue
        if fobj.get("module_level_changed"):
            mod_changed.add(p)
        for sym in fobj.get("symbols") or []:
            qname = sym.get("qualified_name") or sym.get("name") or ""
            kind = (sym.get("kind") or "").lower()
            if not qname:
                continue
            full = f"{p}:{qname}"
            if kind in ("function", "async_function", "method", "async_method"):
                funcs.add(full)
            elif kind == "class":
                classes.add(full)
            else:
                funcs.add(full)
    return sorted(funcs), sorted(classes), sorted(mod_changed)


def extract_m4_symbols(prov_json):
    out = set()
    for item in prov_json.get("changed_functions") or []:
        if isinstance(item, str):
            out.add(item)
        elif isinstance(item, dict):
            f = (item.get("file") or item.get("path") or "").replace("\\", "/")
            sym = item.get("qualified_name") or item.get("function") or item.get("name") or ""
            if f and sym:
                out.add(f"{f}:{sym}")
            elif sym:
                out.add(sym)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--m4-ref", default="origin/m4-review-response")
    ap.add_argument("--m3-ref", default="origin/m3_update")
    ap.add_argument("--m3-run", default="20261225-182416")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    m4_sha = git_rev(args.repo, args.m4_ref)
    m3_sha = git_rev(args.repo, args.m3_ref)
    fix_rows = list(csv.DictReader(io.StringIO(git_show(args.repo, args.m4_ref, "experiments/m4/stage-d-handoff/fix_shas.csv").decode("utf-8-sig"))))
    m3_src = git_show(args.repo, args.m3_ref, "src/hybrid_selector.py").decode("utf-8", errors="replace")

    # Inspect M3 hybrid_selector.py for recognition of the 4 M4 reason values & unknown-reason handling
    parser_recognition = {}
    for rc in M4_NEW_REASONS:
        parser_recognition[rc] = len(re.findall(re.escape(rc), m3_src))
    # Check if M3 has explicit unknown-reason rejection or pass-through
    unknown_reason_matches = [
        line.strip() for line in m3_src.splitlines()
        if any(k in line.lower() for k in ("unknown_reason", "valid_reason", "allowed_reason", "reason_code"))
    ][:15]

    m4_reason_counts = collections.Counter()
    m3_arm_reason_counts = {a: collections.Counter() for a in ("A", "B", "C", "D")}
    per_fix_reasons = []
    symbol_comparisons = []

    for fr in fix_rows:
        fid = fr["fix_id"]
        m4_dyn = json.loads(git_show(args.repo, args.m4_ref, f"experiments/m4/dynamic-selection/{fid}.json").decode("utf-8"))
        m4_prov = json.loads(git_show(args.repo, args.m4_ref, f"experiments/m4/dynamic-selection/{fid}.provenance.json").decode("utf-8"))
        m3_cs = json.loads(git_show(args.repo, args.m3_ref, f"experiments/m3/evaluation/{args.m3_run}/{fid}/changed_symbols.json").decode("utf-8"))

        # M4 reasons per test_id
        m4_test_reasons = {}
        f_m4_rc = collections.Counter()
        for item in m4_dyn.get("selected_tests") or []:
            if isinstance(item, dict):
                tid = item["test_id"]
                rcs = item.get("reason_codes") or ([item["reason"]] if item.get("reason") else [])
                m4_test_reasons[tid] = set(rcs)
                for r in rcs:
                    m4_reason_counts[r] += 1
                    f_m4_rc[r] += 1

        # Compare M3 Arm B decisions against M4's reasons for every M4-selected test
        m3_b = json.loads(git_show(args.repo, args.m3_ref, f"experiments/m3/evaluation/{args.m3_run}/{fid}/arm_B/hybrid_results.json").decode("utf-8"))
        m3_b_map = {d["test_id"]: set(d.get("reason_codes") or []) for d in m3_b.get("decisions", [])}
        dropped_reasons = collections.Counter()
        for tid, rset in m4_test_reasons.items():
            got = m3_b_map.get(tid, set())
            for r in rset - got:
                dropped_reasons[r] += 1

        for arm in ("A", "B", "C", "D"):
            m3_a = json.loads(git_show(args.repo, args.m3_ref, f"experiments/m3/evaluation/{args.m3_run}/{fid}/arm_{arm}/hybrid_results.json").decode("utf-8"))
            for d in m3_a.get("decisions", []):
                for r in d.get("reason_codes") or []:
                    m3_arm_reason_counts[arm][r] += 1

        per_fix_reasons.append({
            "fix_id": fid,
            "m4_reasons": dict(f_m4_rc),
            "m4_reasons_dropped_in_m3_arm_B": dict(dropped_reasons),
        })

        # Symbol comparison (production-scope functions/methods vs M4 interim changed_functions)
        m3_syms, m3_classes, m3_mod_changed = extract_m3_symbols(m3_cs)
        m4_syms = extract_m4_symbols(m4_prov)
        m4_file_fallback = list(m4_prov.get("file_level_fallback") or [])
        s3, s4 = set(m3_syms), set(m4_syms)
        symbol_comparisons.append({
            "fix_id": fid,
            "m3_changed_symbols_raw_keys": sorted(m3_cs.keys()),
            "m3_changed_symbols_count": len(m3_syms),
            "m3_changed_classes": m3_classes,
            "m3_module_level_changed_files": m3_mod_changed,
            "m4_changed_functions_count": len(m4_syms),
            "m3_symbols": m3_syms,
            "m4_functions": m4_syms,
            "m4_file_level_fallback": m4_file_fallback,
            "exact_overlap": sorted(s3 & s4),
            "only_in_m3": sorted(s3 - s4),
            "only_in_m4": sorted(s4 - s3),
        })

    os.makedirs(args.out_dir, exist_ok=True)
    report_json = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "tool": f"audit_m3_m4_crosswalk.py {VERSION}",
        "m4_sha": m4_sha,
        "m3_sha": m3_sha,
        "m3_run": args.m3_run,
        "m4_new_reasons_in_m3_source_occurrences": parser_recognition,
        "m4_reason_counts_all_5_fixes": dict(m4_reason_counts),
        "m3_arm_reason_counts": {a: dict(c) for a, c in m3_arm_reason_counts.items()},
        "per_fix_reason_preservation": per_fix_reasons,
        "symbol_comparisons": symbol_comparisons,
        "m3_unknown_reason_code_snippets": unknown_reason_matches,
    }
    json_path = os.path.join(args.out_dir, "m3_m4_reason_and_symbol_crosswalk.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report_json, fh, indent=2)

    # Markdown summary
    md = [
        f"# M3 (`{m3_sha[:7]}`) vs M4 (`{m4_sha[:7]}`) Cross-Interface Reason-Code & Symbol Audit (Finding H1)",
        "",
        f"- Generated: `{report_json['generated_utc']}` by `audit_m3_m4_crosswalk.py {VERSION}`",
        f"- M4 ref: `{args.m4_ref}` @ `{m4_sha}`",
        f"- M3 ref: `{args.m3_ref}` @ `{m3_sha}` (run `{args.m3_run}`)",
        "",
        "## 1. M4 Four New Reason Values Crosswalk",
        "",
        "| Reason Value | Occurrences in M4 (`dynamic-selection/`) | Preserved in M3 Arm B | Referenced in `src/hybrid_selector.py` | Status |",
        "|---|---:|---:|---:|---|",
    ]
    for rc in M4_NEW_REASONS:
        m4c = m4_reason_counts.get(rc, 0)
        m3b = m3_arm_reason_counts["B"].get(rc, 0)
        refs = parser_recognition[rc]
        st = "MATCH" if m4c == m3b else f"DIFF (M4={m4c}, M3_B={m3b})"
        md.append(f"| `{rc}` | {m4c} | {m3b} | {refs} | {st} |")

    md.extend([
        "",
        "### All Reason Codes Dropped Between M4 `dynamic-selection/` and M3 Arm B",
    ])
    any_drop = False
    for r in per_fix_reasons:
        if r["m4_reasons_dropped_in_m3_arm_B"]:
            any_drop = True
            md.append(f"- `{r['fix_id']}`: {r['m4_reasons_dropped_in_m3_arm_B']}")
    if not any_drop:
        md.append("- **None (0 M4 reason codes dropped across all 5 fixes in M3 Arm B).**")

    md.extend([
        "",
        "## 2. M3 `changed_symbols.json` vs M4 Interim `changed_functions` Across All 5 Fixes",
        "",
        "| Fix | M3 Symbols | M4 Functions | M4 File-Level Fallback | Exact Overlap | Only in M3 | Only in M4 |",
        "|---|---:|---:|---|---:|---|---|",
    ])
    for s in symbol_comparisons:
        fb_strs = [x.get("file", str(x)) if isinstance(x, dict) else str(x) for x in s["m4_file_level_fallback"]]
        md.append(
            f"| `{s['fix_id']}` | {s['m3_changed_symbols_count']} | {s['m4_changed_functions_count']} "
            f"| {', '.join(fb_strs) or 'none'} | {len(s['exact_overlap'])} "
            f"| {', '.join('`'+x+'`' for x in s['only_in_m3'][:5]) or 'none'} "
            f"| {', '.join('`'+x+'`' for x in s['only_in_m4'][:5]) or 'none'} |"
        )
    md.extend([
        "",
        "## 3. Known Limitations & Remaining Contract Items",
        "- M4's selector (`1bbf2cc`) still performs its own interim AST function extraction rather than directly consuming M3's `changed_symbols.json`; differences above document the exact gap until M4 consumes M3's authoritative file or both teams formally ratify the interim mapping.",
        "- M4's cached-function helper rule (`1bbf2cc`) follows calls by name across modules but does **not** follow import aliases, callbacks, or dynamic dispatch (Finding H2 — documented limitation).",
        "- Formal M3/M4 sign-off on `contracts/m3-m4-hybrid-contract.md` remains open.",
    ])

    md_path = os.path.join(args.out_dir, "m3_m4_reason_and_symbol_crosswalk.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    print(f"Wrote {md_path} and {json_path}")
    for s in symbol_comparisons:
        print(f"  {s['fix_id']}: m3={s['m3_changed_symbols_count']} m4={s['m4_changed_functions_count']} overlap={len(s['exact_overlap'])} only_m3={s['only_in_m3']} only_m4={s['only_in_m4']} fb={s['m4_file_level_fallback']}")
    print("  M4 new reason preservation (M4 -> M3_B):", {rc: (m4_reason_counts.get(rc, 0), m3_arm_reason_counts["B"].get(rc, 0)) for rc in M4_NEW_REASONS})


if __name__ == "__main__":
    main()
