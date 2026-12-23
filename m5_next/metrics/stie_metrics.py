#!/usr/bin/env python3
"""Reference calculation of the integrated STIE evaluation metrics (version 1.1.0).

  python stie_metrics.py --input eval_input.json --out out_dir [--pairs C:A D:B B:A D:C]
                         [--miss-review miss_review.csv] [--bootstrap 2000 --seed 1]
                         [--strict-duplicates]

Input: eval_input.json (schema "stie-eval-input/1.0.0" or "stie-eval-input/1.1.0";
       described in metric_dictionary.md; an example is in examples/).
Output (in --out): integrated_metrics.csv (one row per revision and arm), arm_summary.csv,
                   paired_comparisons.csv, misses_prefill.csv, metrics_run.json (provenance).

Key rules (full text in metric_dictionary.md):
 * A metric whose denominator is zero or whose input is missing is "N/A" with a reason.
 * A revision whose reference run is incomplete, or an arm whose analysis is incomplete,
   is not computed at all.
 * Skipped, excluded, error, and missing tests are never selectable. A selected ID absent
   from the reference suite never counts as selected.
 * Duplicate selected IDs, duplicate label IDs, or duplicate reference node IDs are
   explicitly detected and reported (and rejected with --strict-duplicates).
 * A missing attempt is never a pass. Misses are listed individually, never only as a %.
 * Selected-run and end-to-end speedup AND relative time saved are reported separately.
 * Duration-weighted reduction, storage/database size, and rerun cost are reported (or N/A).
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import math
import os
import random
import statistics
import sys

VERSION = "1.1.0"
SUPPORTED_SCHEMAS = ("stie-eval-input/1.0.0", "stie-eval-input/1.1.0")
NA = "N/A"
SELECTABLE = ("passed", "failed")


# ------------------------------------------------------------------ small helpers
def ratio(num, den):
    return None if not den else num / den


def wilson(k, n, z=1.96):
    if n <= 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def boot_ci(values, seed, reps, stat=statistics.median):
    if len(values) < 5 or reps <= 0:
        return None
    rng = random.Random(seed)
    stats = sorted(stat([rng.choice(values) for _ in values]) for _ in range(reps))
    return stats[int(0.025 * (reps - 1))], stats[int(0.975 * (reps - 1))]


def spread(values):
    if not values:
        return None
    qs = statistics.quantiles(values, n=4) if len(values) >= 2 else [values[0], values[0], values[0]]
    return {
        "n": len(values),
        "median": statistics.median(values),
        "q1": qs[0],
        "q3": qs[2],
        "min": min(values),
        "max": max(values),
    }


def fmt(v, nd=4):
    if v is None:
        return NA
    if isinstance(v, float):
        return round(v, nd)
    return v


def find_duplicates(items):
    """Return sorted list of duplicate values and total excess duplicate count."""
    if not items:
        return [], 0
    counts = collections.Counter(items)
    dups = sorted(k for k, v in counts.items() if v > 1)
    excess = sum(v - 1 for v in counts.values() if v > 1)
    return dups, excess


def parse_json_no_duplicate_keys(raw_text):
    """Parse JSON while recording duplicate object keys (e.g. duplicate node IDs in dicts)."""
    dup_keys = []

    def hook(pairs):
        seen = set()
        obj = {}
        for k, v in pairs:
            if k in seen:
                dup_keys.append(k)
            seen.add(k)
            obj[k] = v
        return obj

    data = json.loads(raw_text, object_pairs_hook=hook)
    return data, dup_keys


# ------------------------------------------------------------------ one revision x one arm
def compute(rev, arm_name, arm, strict_duplicates=False):
    ref = rev.get("reference", {})
    row = {
        "revision_id": rev["revision_id"],
        "base_sha": rev.get("base_sha"),
        "head_sha": rev.get("head_sha"),
        "arm": arm_name,
        "mode": arm.get("mode") or ("enforced" if arm.get("fallback_enabled") else "shadow"),
        "status": "computed",
    }
    na = {}
    if not ref.get("complete", False):
        row["status"] = "not_computed_reference_incomplete"
        return row, na, [], set()
    if not arm.get("complete", False):
        row["status"] = "not_computed_arm_incomplete"
        return row, na, [], set()

    outcomes = ref.get("tests", {})
    # Optional explicit duplicate count from reference XML/parser
    ref_dup_ids = list(ref.get("duplicate_test_ids") or [])
    row["reference_duplicate_ids_count"] = len(ref_dup_ids)

    raw_list = list(arm.get("selected") or [])
    sel_dups, sel_dup_excess = find_duplicates(raw_list)
    row["duplicate_selected_ids_count"] = sel_dup_excess
    row["duplicate_selected_ids"] = ";".join(sel_dups) if sel_dups else None

    labels = rev.get("labels")
    lab_list = list(labels or [])
    lab_dups, lab_dup_excess = find_duplicates(lab_list)
    row["duplicate_labels_count"] = None if labels is None else lab_dup_excess
    row["duplicate_labels"] = (";".join(lab_dups) if lab_dups else None) if labels is not None else None

    if strict_duplicates and (sel_dup_excess > 0 or lab_dup_excess > 0 or ref_dup_ids):
        parts = []
        if ref_dup_ids:
            parts.append(f"reference_dups={len(ref_dup_ids)}")
        if sel_dup_excess:
            parts.append(f"selected_dups={sel_dup_excess}")
        if lab_dup_excess:
            parts.append(f"label_dups={lab_dup_excess}")
        raise ValueError(
            f"Duplicate node IDs detected for revision={rev['revision_id']} arm={arm_name}: " + ", ".join(parts)
        )

    excluded = set(rev.get("excluded_ids") or [])
    universe = {t for t, o in outcomes.items() if o in SELECTABLE} - excluded
    row["reference_tests"] = len(outcomes)
    row["reference_not_selectable"] = len(outcomes) - len(universe)
    row["reference_failed"] = sum(1 for o in outcomes.values() if o == "failed")
    row["reference_error"] = sum(1 for o in outcomes.values() if o == "error")
    row["reference_skipped"] = sum(1 for o in outcomes.values() if o == "skipped")
    row["reference_missing"] = sum(1 for o in outcomes.values() if o == "missing")
    row["reference_error_or_missing"] = row["reference_error"] + row["reference_missing"]
    if not universe:
        row["status"] = "not_computed_no_universe"
        return row, na, [], set()

    raw = set(raw_list)
    sel = raw & universe
    row["universe_size"] = len(universe)
    row["selected_count"] = len(sel)
    row["selected_not_in_reference"] = len(raw - set(outcomes))
    row["selected_not_selectable"] = len((raw & set(outcomes)) - universe)
    row["test_reduction"] = 1 - len(sel) / len(universe)
    if not sel:
        row["empty_selection"] = "yes"

    # ---- duration-weighted reduction (D4)
    test_durs = ref.get("test_durations_s")
    if isinstance(test_durs, dict):
        missing_dur = [t for t in universe if t not in test_durs or test_durs[t] is None]
        if missing_dur:
            na["duration_weighted_reduction"] = f"missing per-test duration for {len(missing_dur)} universe tests"
        else:
            tot_dur = sum(float(test_durs[t]) for t in universe)
            if tot_dur <= 0:
                na["duration_weighted_reduction"] = "zero total universe duration"
            else:
                sel_dur = sum(float(test_durs[t]) for t in sel)
                row["duration_weighted_reduction"] = 1 - sel_dur / tot_dur
    else:
        na["duration_weighted_reduction"] = "per-test durations not supplied"

    # ---- labels
    lab_all = set(lab_list)
    lab = lab_all & universe
    row["labels_total"] = None if labels is None else len(lab_all)
    row["labels_in_universe"] = None if labels is None else len(lab)
    row["labels_outside_universe"] = None if labels is None else len(lab_all - universe)
    misses = []
    if labels is None:
        na["test_level_recall"] = na["change_level_detected"] = "labels missing"
    elif not lab:
        na["test_level_recall"] = na["change_level_detected"] = "no fault-revealing label in the universe"
    else:
        hits = lab & sel
        row["hits"] = len(hits)
        row["test_level_recall"] = len(hits) / len(lab)
        row["change_level_detected"] = 1 if hits else 0
        misses = sorted(lab - sel)
        inv = arm.get("inventory")
        if inv is not None:
            outside = lab - set(inv)
            row["labels_outside_selector_inventory"] = len(outside)
            den = len(lab) - len(outside)
            if den:
                row["test_level_recall_within_inventory"] = len(hits) / den
            else:
                na["test_level_recall_within_inventory"] = "every label is outside the selector's inventory"
    row["misses"] = None if (labels is None or not lab) else len(misses)

    # ---- time metrics (D4: speedup AND relative time saved reported separately)
    full = ref.get("full_suite_s")
    exe, ana = arm.get("execution_s"), arm.get("analysis_s")
    row["full_suite_s"], row["analysis_s"], row["execution_s"] = full, ana, exe
    row["execution_source"] = arm.get("execution_source", "measured")
    for k in ("coverage_collection_s", "coverage_export_s", "setup_s"):
        row[k] = arm.get(k)
    if full and exe and exe > 0:
        row["selected_run_speedup"] = full / exe
        row["selected_run_relative_time_saved"] = (full - exe) / full
    else:
        msg = "no full-suite time" if not full else ("empty selection or zero execution time" if exe == 0 else "no selected-run time")
        na["selected_run_speedup"] = msg
        na["selected_run_relative_time_saved"] = msg

    parts = {k: arm.get(k) for k in ("analysis_s", "execution_s", "setup_s", "coverage_collection_s", "coverage_export_s")}
    miss = [k for k, v in parts.items() if v is None]
    amort = max(1, int(arm.get("amortization_runs", 1)))
    row["e2e_amortization_runs"] = amort
    if full and not miss:
        e2e = parts["analysis_s"] + parts["execution_s"] + parts["setup_s"] + (parts["coverage_collection_s"] + parts["coverage_export_s"]) / amort
        row["end_to_end_s"] = e2e
        if e2e > 0:
            row["end_to_end_speedup"] = full / e2e
            row["end_to_end_relative_time_saved"] = (full - e2e) / full
        else:
            na["end_to_end_speedup"] = "zero end-to-end time"
            na["end_to_end_relative_time_saved"] = "zero end-to-end time"
    else:
        msg = "no full-suite time" if not full else "missing components: " + ", ".join(miss)
        na["end_to_end_speedup"] = msg
        na["end_to_end_relative_time_saved"] = msg

    wc = ref.get("full_suite_with_coverage_s")
    if full and wc:
        row["coverage_collection_overhead_ratio"] = wc / full
    else:
        na["coverage_collection_overhead_ratio"] = "needs full-suite time with and without coverage"

    # ---- storage / database size and rerun cost (D4 overhead)
    for k in ("storage_bytes", "db_size_bytes", "rerun_cost_s", "worker_seconds"):
        v = arm.get(k)
        if v is None:
            row[k] = None
            na[k] = "not supplied"
        else:
            row[k] = v

    # ---- fallback
    if arm.get("fallback_enabled"):
        row["fallback_triggered"] = "yes" if arm.get("fallback_triggered") else "no"
        row["fallback_tier"] = arm.get("fallback_tier")
    else:
        wt = arm.get("fallback_would_trigger")
        row["fallback_triggered"] = "shadow (off)"
        row["fallback_would_trigger"] = None if wt is None else ("yes" if wt else "no")

    # ---- evidence quality
    uns = rev.get("unstable_in_universe")
    row["unstable_tests_in_universe"] = None if uns is None else len(set(uns) & universe)
    nf, ue = arm.get("no_footprint"), arm.get("unknown_evidence")
    row["missing_footprint_or_unknown_evidence"] = (
        None if (nf is None and ue is None) else len((set(nf or []) | set(ue or [])) & universe)
    )
    return row, na, misses, universe


# ------------------------------------------------------------------ the whole input
def evaluate(data, pairs, miss_review, reps, seed, strict_duplicates=False):
    rows, miss_rows, detail = [], [], {}
    for rev in data["revisions"]:
        for arm_name, arm in rev["arms"].items():
            row, na, misses, uni = compute(rev, arm_name, arm, strict_duplicates=strict_duplicates)
            row["na_reasons"] = "; ".join(f"{k}: {v}" for k, v in na.items())
            rows.append(row)
            detail[(rev["revision_id"], arm_name)] = row
            for t in misses:
                miss_rows.append({
                    "revision_id": rev["revision_id"],
                    "base_sha": rev.get("base_sha"),
                    "head_sha": rev.get("head_sha"),
                    "changed_source": ";".join(rev.get("changed_source") or []),
                    "test_id": t,
                    "arm": arm_name,
                    "selected": "no",
                    "evidence_available_to_selector": "",
                    "fallback_status": row.get("fallback_triggered", ""),
                    "fallback_reason_code": "",
                    "cause_category": "",
                    "supporting_evidence": "",
                    "issue_status": "open",
                    "reviewer_m5": "",
                    "reviewer_m3": "",
                    "review_date": "",
                })

    # ---------------- aggregate per arm
    reviewed = {}
    if miss_review and os.path.exists(miss_review):
        with open(miss_review, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                reviewed[(r["revision_id"], r["arm"], r["test_id"])] = (r.get("cause_category") or "").strip() or "unreviewed"

    summary = []
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        ok = [r for r in rs if r["status"] == "computed"]
        s = {
            "arm": arm,
            "revisions_total": len(rs),
            "revisions_computed": len(ok),
            "modes": "/".join(sorted({r["mode"] for r in ok})),
        }
        red = [r["test_reduction"] for r in ok]
        sp = spread(red)
        s["test_reduction_median"], s["test_reduction_q1"], s["test_reduction_q3"] = (sp["median"], sp["q1"], sp["q3"]) if sp else (None,) * 3
        s["test_reduction_min"], s["test_reduction_max"] = (sp["min"], sp["max"]) if sp else (None, None)
        ci = boot_ci(red, seed, reps)
        s["test_reduction_median_ci95"] = None if not ci else f"{ci[0]:.4f}..{ci[1]:.4f}"

        dw = [r["duration_weighted_reduction"] for r in ok if r.get("duration_weighted_reduction") is not None]
        sp_dw = spread(dw)
        s["duration_weighted_reduction_n"] = len(dw)
        s["duration_weighted_reduction_median"] = sp_dw["median"] if sp_dw else None
        s["duration_weighted_reduction_min"], s["duration_weighted_reduction_max"] = (sp_dw["min"], sp_dw["max"]) if sp_dw else (None, None)

        lab = [r for r in ok if "hits" in r]
        s["revisions_with_labels"] = len(lab)
        hits, tot = sum(r["hits"] for r in lab), sum(r["labels_in_universe"] for r in lab)
        s["test_level_recall_micro"] = ratio(hits, tot)
        s["fault_revealing_pairs_hit"], s["fault_revealing_pairs_total"] = (hits, tot) if lab else (None, None)
        s["test_level_recall_macro"] = statistics.mean(r["test_level_recall"] for r in lab) if lab else None
        det = sum(r["change_level_detected"] for r in lab)
        s["change_level_recall"] = ratio(det, len(lab))
        w = wilson(det, len(lab))
        s["change_level_recall_wilson95"] = None if not w else f"{w[0]:.3f}..{w[1]:.3f}"

        for key in (
            "selected_run_speedup",
            "selected_run_relative_time_saved",
            "end_to_end_speedup",
            "end_to_end_relative_time_saved",
            "coverage_collection_overhead_ratio",
            "storage_bytes",
            "db_size_bytes",
            "rerun_cost_s",
            "worker_seconds",
        ):
            vals = [r[key] for r in ok if r.get(key) is not None]
            sp = spread(vals)
            s[key + "_n"] = len(vals)
            s[key + "_median"] = sp["median"] if sp else None
            s[key + "_min"], s[key + "_max"] = (sp["min"], sp["max"]) if sp else (None, None)
            ci = boot_ci(vals, seed, reps)
            s[key + "_median_ci95"] = None if not ci else f"{ci[0]:.3f}..{ci[1]:.3f}"

        enf = [r for r in ok if r["mode"] == "enforced"]
        s["fallback_rate"] = ratio(sum(1 for r in enf if r["fallback_triggered"] == "yes"), len(enf)) if enf else None
        tiers = {}
        for r in enf:
            if r["fallback_triggered"] == "yes":
                t = str(r.get("fallback_tier") if r.get("fallback_tier") is not None else "none")
                tiers[t] = tiers.get(t, 0) + 1
        s["fallback_tiers"] = ";".join(f"{t}:{n}" for t, n in sorted(tiers.items())) or None
        for key in ("unstable_tests_in_universe", "missing_footprint_or_unknown_evidence"):
            vals = [r[key] for r in ok if r.get(key) is not None]
            s[key + "_total"], s[key + "_n"] = (sum(vals), len(vals)) if vals else (None, 0)
        s["duplicate_selected_ids_total"] = sum(r.get("duplicate_selected_ids_count", 0) or 0 for r in ok)
        s["duplicate_labels_total"] = sum(r.get("duplicate_labels_count", 0) or 0 for r in ok)
        s["misses_total"] = sum(r["misses"] for r in ok if r.get("misses") is not None) if lab else None
        by = {}
        for m in miss_rows:
            if m["arm"] == arm:
                by[reviewed.get((m["revision_id"], arm, m["test_id"]), "unreviewed")] = by.get(
                    reviewed.get((m["revision_id"], arm, m["test_id"]), "unreviewed"), 0
                ) + 1
        s["misses_by_cause"] = ";".join(f"{k}:{v}" for k, v in sorted(by.items())) or None
        summary.append(s)

    # ---------------- paired comparisons (X minus Y on the same revisions)
    paired = []
    for x, y in pairs:
        both = [
            (detail[(r, x)], detail[(r, y)])
            for r in sorted({k[0] for k in detail})
            if (r, x) in detail
            and (r, y) in detail
            and detail[(r, x)]["status"] == "computed"
            and detail[(r, y)]["status"] == "computed"
        ]
        p = {"comparison": f"{x} vs {y}", "revisions_paired": len(both)}
        d = [a["test_reduction"] - b["test_reduction"] for a, b in both]
        p["test_reduction_diff_median"] = statistics.median(d) if d else None
        ci = boot_ci(d, seed, reps)
        p["test_reduction_diff_ci95"] = None if not ci else f"{ci[0]:.4f}..{ci[1]:.4f}"

        dwd = [
            a["duration_weighted_reduction"] - b["duration_weighted_reduction"]
            for a, b in both
            if a.get("duration_weighted_reduction") is not None and b.get("duration_weighted_reduction") is not None
        ]
        p["duration_weighted_reduction_diff_median"] = statistics.median(dwd) if dwd else None
        p["duration_weighted_reduction_pairs"] = len(dwd)

        lab = [(a, b) for a, b in both if "hits" in a and "hits" in b]
        rd = [a["test_level_recall"] - b["test_level_recall"] for a, b in lab]
        p["revisions_paired_with_labels"] = len(lab)
        p["test_level_recall_diff_median"] = statistics.median(rd) if rd else None
        p["change_detected_only_" + x] = sum(1 for a, b in lab if a["change_level_detected"] and not b["change_level_detected"])
        p["change_detected_only_" + y] = sum(1 for a, b in lab if b["change_level_detected"] and not a["change_level_detected"])

        sr = [a["selected_run_speedup"] / b["selected_run_speedup"] for a, b in both if a.get("selected_run_speedup") and b.get("selected_run_speedup")]
        p["selected_run_speedup_ratio_median"] = statistics.median(sr) if sr else None
        p["selected_run_speedup_pairs"] = len(sr)

        srs = [
            a["selected_run_relative_time_saved"] - b["selected_run_relative_time_saved"]
            for a, b in both
            if a.get("selected_run_relative_time_saved") is not None and b.get("selected_run_relative_time_saved") is not None
        ]
        p["selected_run_relative_time_saved_diff_median"] = statistics.median(srs) if srs else None

        er = [a["end_to_end_speedup"] / b["end_to_end_speedup"] for a, b in both if a.get("end_to_end_speedup") and b.get("end_to_end_speedup")]
        p["end_to_end_speedup_ratio_median"] = statistics.median(er) if er else None
        p["end_to_end_speedup_pairs"] = len(er)
        er_ci = boot_ci(er, seed, reps)
        p["end_to_end_speedup_ratio_ci95"] = None if not er_ci else f"{er_ci[0]:.4f}..{er_ci[1]:.4f}"

        ers = [
            a["end_to_end_relative_time_saved"] - b["end_to_end_relative_time_saved"]
            for a, b in both
            if a.get("end_to_end_relative_time_saved") is not None and b.get("end_to_end_relative_time_saved") is not None
        ]
        p["end_to_end_relative_time_saved_diff_median"] = statistics.median(ers) if ers else None

        p["note"] = "n < 5: no confidence interval" if len(both) < 5 else ""
        paired.append(p)
    return rows, summary, paired, miss_rows


def write_csv(path, rows, first=()):
    keys = list(first)
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(keys)
        for r in rows:
            w.writerow([fmt(r.get(k)) for k in keys])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs", nargs="*", default=["C:A", "D:B", "B:A", "D:C"], help="X:Y means X compared with Y")
    ap.add_argument("--miss-review", default=None)
    ap.add_argument("--bootstrap", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--strict-duplicates", action="store_true", help="Fail instead of reporting duplicate node IDs")
    a = ap.parse_args()
    with open(a.input, "rb") as fh:
        raw = fh.read()
    data, dup_json_keys = parse_json_no_duplicate_keys(raw.decode("utf-8-sig"))
    if data.get("schema") not in SUPPORTED_SCHEMAS:
        sys.exit(f"unexpected input schema {data.get('schema')!r}; expected one of {SUPPORTED_SCHEMAS}")
    if dup_json_keys and a.strict_duplicates:
        sys.exit(f"duplicate JSON object keys detected ({len(dup_json_keys)}): {dup_json_keys[:10]}")
    os.makedirs(a.out, exist_ok=True)
    pairs = [tuple(p.split(":")) for p in a.pairs]
    rows, summary, paired, misses = evaluate(
        data, pairs, a.miss_review, a.bootstrap, a.seed, strict_duplicates=a.strict_duplicates
    )
    write_csv(os.path.join(a.out, "integrated_metrics.csv"), rows, ("revision_id", "arm", "mode", "status", "universe_size", "selected_count", "test_reduction"))
    write_csv(os.path.join(a.out, "arm_summary.csv"), summary, ("arm", "revisions_total", "revisions_computed"))
    write_csv(os.path.join(a.out, "paired_comparisons.csv"), paired, ("comparison", "revisions_paired"))
    write_csv(os.path.join(a.out, "misses_prefill.csv"), misses or [{"revision_id": ""}], ("revision_id", "base_sha", "head_sha", "changed_source", "test_id", "arm", "selected"))
    with open(os.path.join(a.out, "metrics_run.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {
                "tool": f"stie_metrics.py {VERSION}",
                "command": "python stie_metrics.py " + " ".join(sys.argv[1:]),
                "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "input_schema": data.get("schema"),
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "input_provenance": data.get("provenance"),
                "duplicate_json_keys_count": len(dup_json_keys),
                "duplicate_json_keys_sample": dup_json_keys[:20],
                "strict_duplicates": a.strict_duplicates,
                "bootstrap": a.bootstrap,
                "seed": a.seed,
                "pairs": a.pairs,
                "revisions": len(data["revisions"]),
                "rows": len(rows),
                "misses_listed": len(misses),
            },
            fh,
            indent=2,
        )
    print(f"{len(rows)} revision/arm rows, {len(summary)} arms, {len(paired)} comparisons, {len(misses)} misses listed -> {a.out}")
    if dup_json_keys:
        print(f"  WARNING: {len(dup_json_keys)} duplicate JSON object keys detected in input!")
    for s in summary:
        print(
            f"  arm {s['arm']}: computed {s['revisions_computed']}/{s['revisions_total']}, "
            f"median reduction {fmt(s['test_reduction_median'])}, "
            f"recall(micro) {fmt(s['test_level_recall_micro'])} ({s['fault_revealing_pairs_hit']}/{s['fault_revealing_pairs_total']}), "
            f"change-level {fmt(s['change_level_recall'])}"
        )


if __name__ == "__main__":
    main()
