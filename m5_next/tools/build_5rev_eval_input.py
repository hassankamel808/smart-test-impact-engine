#!/usr/bin/env python3
"""Build stie-eval-input/1.1.0 for the five M4 revisions + M3 A-D outputs (read-only from git refs).

Usage (pre-oracle today — labels stay null, recall stays N/A):
  python build_5rev_eval_input.py --repo C:\\Users\\iTECH\\stie-m5-upload ^
    --m4-ref origin/m4-review-response --m3-ref origin/m3_update --m3-run 20261225-182416 ^
    --out m5_next/evidence_v2/integrated_5rev_pre_oracle/eval_input_5rev.json

Usage (after Step 7 oracle labels exist):
  python build_5rev_eval_input.py ... --labels-dir path/to/confirmed_labels --out eval_input_5rev_final.json

Safety & integrity rules:
 * Never invents labels; when --labels-dir is omitted, `labels` is `null` (stie_metrics emits N/A).
 * Only loads labels with `status == "confirmed"` from fault_labels.json files.
 * Strictly respects `analysis_completeness`: M3 arms whose `analysis_completeness != "complete"`
   (currently Arms C and D, both `partial`) are marked `complete: false` so stie_metrics.py
   quarantines them as `not_computed_arm_incomplete` (P0.2). A separate descriptive CSV records
   their partial selection counts without treating them as complete comparable arms.
 * Preserves JUnit <error> vs <failure> separately; worst outcome wins on duplicate IDs.
 * Keeps single-run per-fix Docker overhead separate from M4's 3-repeat paired-timings experiment.
"""
import argparse
import collections
import csv
import datetime
import io
import json
import os
import subprocess
import xml.etree.ElementTree as ET

VERSION = "1.1.0"
OUTCOME_SEVERITY = {"error": 4, "failed": 3, "passed": 2, "skipped": 1}


def git_rev(repo, ref):
    return subprocess.check_output(["git", "-C", repo, "rev-parse", ref], text=True).strip()


def git_show(repo, ref, path):
    return subprocess.check_output(["git", "-C", repo, "show", f"{ref}:{path}"], stderr=subprocess.PIPE)


def _xml_nodeid(tc):
    parts = tc.get("classname", "").split(".")
    i = next((k for k, p in enumerate(parts) if p.startswith("test_")), None)
    if i is None:
        return None
    return "::".join(["/".join(parts[: i + 1]) + ".py"] + parts[i + 1 :] + [tc.get("name")])


def read_junit_xml_bytes(xml_bytes):
    out, durs, dups = {}, {}, set()
    root = ET.fromstring(xml_bytes)
    for tc in root.iter("testcase"):
        n = _xml_nodeid(tc)
        if not n:
            continue
        if tc.find("error") is not None:
            o = "error"
        elif tc.find("failure") is not None:
            o = "failed"
        elif tc.find("skipped") is not None:
            o = "skipped"
        else:
            o = "passed"
        t = float(tc.get("time") or 0.0)
        if n in out:
            dups.add(n)
            if OUTCOME_SEVERITY[o] > OUTCOME_SEVERITY[out[n]]:
                out[n] = o
            durs[n] = max(durs[n], t)
        else:
            out[n] = o
            durs[n] = t
    return out, durs, sorted(dups)


def load_baseline_csv(repo, m4_ref, rel_path):
    """Return dict[(fix_id, selector)] -> list of test_ids."""
    by_key = collections.defaultdict(list)
    raw = git_show(repo, m4_ref, rel_path).decode("utf-8-sig")
    for row in csv.DictReader(io.StringIO(raw)):
        by_key[(row["fix_id"], row["selector"])].append(row["test_id"])
    return by_key


def load_confirmed_labels(labels_dir, fix_id, base_sha, head_sha):
    if not labels_dir:
        return None
    candidates = [
        os.path.join(labels_dir, f"{fix_id}_fault_labels.json"),
        os.path.join(labels_dir, fix_id, "fault_labels.json"),
        os.path.join(labels_dir, "fault_labels.json"),
    ]
    for path in candidates:
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig") as fh:
                data = json.load(fh)
            if data.get("fix_id") == fix_id:
                if data.get("base_sha") != base_sha or data.get("head_sha") != head_sha:
                    raise ValueError(f"SHA mismatch in {path} for {fix_id}")
                return [
                    item["test_id"]
                    for item in data.get("fault_revealing_tests", [])
                    if item.get("status") == "confirmed"
                ]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--m4-ref", default="origin/m4-review-response")
    ap.add_argument("--m3-ref", default="origin/m3_update")
    ap.add_argument("--m3-run", default="20261225-182416")
    ap.add_argument("--labels-dir", default=None, help="Directory of validated fault_labels.json files (omit for pre-oracle)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--partial-csv", default=None, help="Optional descriptive CSV for quarantined partial arms (C & D)")
    args = ap.parse_args()

    m4_sha = git_rev(args.repo, args.m4_ref)
    m3_sha = git_rev(args.repo, args.m3_ref)

    fix_rows = list(csv.DictReader(io.StringIO(git_show(args.repo, args.m4_ref, "experiments/m4/stage-d-handoff/fix_shas.csv").decode("utf-8-sig"))))
    path_sel = load_baseline_csv(args.repo, args.m4_ref, "experiments/m4/stage-d-handoff/selected-tests-path.csv")
    cov_sel = load_baseline_csv(args.repo, args.m4_ref, "experiments/m4/stage-d-handoff/selected-tests-coveragepy.csv")
    tm_sel = load_baseline_csv(args.repo, args.m4_ref, "experiments/m4/stage-d-handoff/selected-tests-testmon.csv")

    revs = []
    partial_rows = []

    for fr in fix_rows:
        fid = fr["fix_id"]
        base = fr["parent_sha"]
        head = fr["fix_sha"]
        prod_files = [x for x in fr["production_files"].split("|") if x]

        head_inv = [l.strip() for l in git_show(args.repo, args.m4_ref, f"experiments/m4/revision-data/inventories/{head}.txt").decode("utf-8").splitlines() if l.strip()]
        head_run = json.loads(git_show(args.repo, args.m4_ref, f"experiments/m4/revision-data/full-suite/{head}/run.json").decode("utf-8"))
        head_xml = git_show(args.repo, args.m4_ref, f"experiments/m4/revision-data/full-suite/{head}/junit.xml")
        outcomes, durs, dup_ids = read_junit_xml_bytes(head_xml)

        snap_manifest = json.loads(git_show(args.repo, args.m4_ref, f"experiments/m4/revision-data/snapshots/{base}/manifest.json").decode("utf-8"))
        snap_timings = json.loads(git_show(args.repo, args.m4_ref, f"experiments/m4/revision-data/snapshots/{base}/timings.json").decode("utf-8"))
        snap_arts = snap_manifest.get("artifacts") or {}
        db_bytes = (snap_arts.get("raw_coverage") or {}).get("size_bytes")
        storage_bytes = sum(int(v.get("size_bytes") or 0) for v in snap_arts.values() if isinstance(v, dict))
        cov_collect_s = round(float(snap_timings["coverage"]), 3) if "coverage" in snap_timings else None
        cov_export_s = round(float(snap_timings["export"]), 3) if "export" in snap_timings else None

        # Use sum of per-test JUnit durations as consistent denominator when execution_s is estimated from JUnit
        # Keep M4's real wall_seconds in provenance; also compute per-test sum for apples-to-apples estimated speedup.
        full_wall_s = float(head_run.get("wall_seconds") or 0.0)
        selectable_ids = {t for t, o in outcomes.items() if o in ("passed", "failed")}
        tot_sel_dur = sum(durs[t] for t in selectable_ids)

        def est_exec(sel_list):
            s = set(sel_list) & selectable_ids
            return round(sum(durs[t] for t in s), 3)

        arms = {}
        # ---- M3 Arms A, B, C, D
        for arm in ("A", "B", "C", "D"):
            arm_base = f"experiments/m3/evaluation/{args.m3_run}/{fid}/arm_{arm}"
            m3_data = json.loads(git_show(args.repo, args.m3_ref, f"{arm_base}/hybrid_results.json").decode("utf-8"))
            dispatched_ids = [
                l.strip()
                for l in git_show(args.repo, args.m3_ref, f"{arm_base}/selected_ids.txt").decode("utf-8").splitlines()
                if l.strip()
            ]
            candidate_ids = [
                l.strip()
                for l in git_show(args.repo, args.m3_ref, f"{arm_base}/candidate_ids.txt").decode("utf-8").splitlines()
                if l.strip()
            ]
            is_complete = (m3_data.get("analysis_completeness") == "complete")
            mode = "shadow" if arm in ("A", "C") else "enforced"
            # Shadow arms (A, C) expand dispatched selected_ids.txt to full suite for safety;
            # evaluate shadow selector reduction/recall on candidate_ids.txt while recording dispatched_ids separately.
            # Enforced arms (B, D) evaluate dispatched_ids (identical to candidate_ids on Arm B; full suite on partial Arm D).
            eval_ids = candidate_ids if mode == "shadow" else dispatched_ids
            fb_enabled = arm in ("B", "D")
            m3_prov = m3_data.get("m4_provenance") or {}
            no_fp = [x["test_id"] for x in (m3_prov.get("mandatory_fallback") or []) if isinstance(x, dict) and x.get("test_id")]
            exec_info = m3_data.get("execution") or {}

            arms[f"arm_{arm}"] = {
                "inventory": head_inv,
                "complete": is_complete,
                "mode": mode,
                "selected": eval_ids,
                "selected_scope": "candidate_ids.txt (shadow recommendation; dispatched=DISPATCH_FULL_SUITE)" if mode == "shadow" else "selected_ids.txt (dispatched execution set)",
                "dispatched_count": len(dispatched_ids),
                "candidate_count": len(candidate_ids),
                "execution_action": exec_info.get("action"),
                "expanded_to_full_suite": exec_info.get("expanded_to_full_suite"),
                "analysis_s": round(float(m3_data["analysis_seconds"]), 6) if m3_data.get("analysis_seconds") is not None else None,
                "execution_s": est_exec(eval_ids),
                "execution_source": "estimated_from_m4_docker_head_junit_per_test_times",
                "setup_s": None,
                "coverage_collection_s": cov_collect_s,
                "coverage_export_s": cov_export_s,
                "storage_bytes": storage_bytes,
                "db_size_bytes": db_bytes,
                "rerun_cost_s": None,
                "worker_seconds": None,
                "amortization_runs": 1,
                "fallback_enabled": fb_enabled,
                "fallback_triggered": bool(m3_data.get("fallback_flag")) if fb_enabled else None,
                "fallback_tier": m3_data.get("fallback_tier") if fb_enabled else None,
                "fallback_would_trigger": bool(m3_data.get("fallback_flag")) if not fb_enabled else None,
                "no_footprint": no_fp,
                "unknown_evidence": [],
            }

            if not is_complete:
                decs = m3_data.get("decisions") or []
                run_c = sum(1 for d in decs if d.get("decision") == "RUN")
                fbk_path_c = sum(1 for d in decs if d.get("decision") == "RUN_FALLBACK" and d.get("fallback_tier") == "PATH_BASED")
                fbk_full_c = sum(1 for d in decs if d.get("decision") == "RUN_FALLBACK" and d.get("fallback_tier") == "FULL_TEST_SUITE")
                fbk_c = sum(1 for d in decs if d.get("decision") == "RUN_FALLBACK")
                skip_c = sum(1 for d in decs if d.get("decision") == "SKIP")
                cand_in_u = set(candidate_ids) & selectable_ids
                disp_in_u = set(dispatched_ids) & selectable_ids
                cand_dw_red = round(1 - sum(durs[t] for t in cand_in_u) / tot_sel_dur, 4) if tot_sel_dur > 0 else None
                disp_dw_red = round(1 - sum(durs[t] for t in disp_in_u) / tot_sel_dur, 4) if tot_sel_dur > 0 else None
                partial_rows.append({
                    "fix_id": fid,
                    "arm": f"arm_{arm}",
                    "status_in_official_metrics": "QUARANTINED_NOT_COMPUTED_ARM_INCOMPLETE",
                    "analysis_completeness": m3_data.get("analysis_completeness"),
                    "completeness_reasons": "; ".join(m3_data.get("completeness_reasons") or []),
                    "execution_safe": m3_data.get("execution_safe"),
                    "execution_action": exec_info.get("action"),
                    "expanded_to_full_suite": exec_info.get("expanded_to_full_suite"),
                    "execution_reason_codes": ";".join(exec_info.get("reason_codes") or []),
                    "universe_selectable": len(selectable_ids),
                    "dispatched_in_universe": len(disp_in_u),
                    "candidate_in_universe": len(cand_in_u),
                    "decision_RUN": run_c,
                    "decision_RUN_FALLBACK_total": fbk_c,
                    "decision_RUN_FALLBACK_path": fbk_path_c,
                    "decision_RUN_FALLBACK_full_suite": fbk_full_c,
                    "decision_SKIP": skip_c,
                    "dispatched_test_reduction": round(1 - len(disp_in_u) / len(selectable_ids), 4),
                    "dispatched_duration_weighted_reduction": disp_dw_red,
                    "descriptive_candidate_test_reduction": round(1 - len(cand_in_u) / len(selectable_ids), 4),
                    "descriptive_candidate_duration_weighted_reduction": cand_dw_red,
                    "analysis_seconds": round(float(m3_data.get("analysis_seconds") or 0.0), 4),
                    "fallback_tier": m3_data.get("fallback_tier"),
                })

        # ---- M4 Benchmarks (reported alongside arms, not as arms)
        for bname, sel_list, is_cov in (
            ("m4_path", path_sel[(fid, "path")], False),
            ("m4_cov_only", cov_sel[(fid, "coverage-only")], True),
            ("m4_cov_conservative", cov_sel[(fid, "coverage-conservative")], True),
            ("m4_testmon", tm_sel[(fid, "testmon")], False),
        ):
            arms[bname] = {
                "inventory": head_inv,
                "complete": True,
                "mode": "shadow",
                "selected": sel_list,
                "analysis_s": None,
                "execution_s": est_exec(sel_list),
                "execution_source": "estimated_from_m4_docker_head_junit_per_test_times",
                "setup_s": None,
                "coverage_collection_s": cov_collect_s if is_cov else None,
                "coverage_export_s": cov_export_s if is_cov else None,
                "storage_bytes": storage_bytes if is_cov else None,
                "db_size_bytes": db_bytes if is_cov else None,
                "rerun_cost_s": None,
                "worker_seconds": None,
                "amortization_runs": 1,
                "fallback_enabled": False,
                "fallback_triggered": None,
                "fallback_tier": None,
                "fallback_would_trigger": None,
                "no_footprint": None,
                "unknown_evidence": None,
            }

        labels = load_confirmed_labels(args.labels_dir, fid, base, head)
        revs.append({
            "revision_id": fid,
            "base_sha": base,
            "head_sha": head,
            "changed_source": prod_files,
            "reference": {
                "complete": True,
                "tests": outcomes,
                "test_durations_s": durs,
                "duplicate_test_ids": dup_ids,
                "full_suite_s": round(tot_sel_dur, 3),
                "full_suite_wall_s_single_run": full_wall_s,
                "full_suite_with_coverage_s": cov_collect_s,
            },
            "labels": labels,
            "unstable_in_universe": [],
            "arms": arms,
        })

    payload = {
        "schema": "stie-eval-input/1.1.0",
        "provenance": {
            "kind": "PRE-ORACLE FIVE-REVISION INTEGRATION (labels pending M2 Step 6)" if not args.labels_dir else "FINAL FIVE-REVISION INTEGRATED EVALUATION",
            "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "builder": f"build_5rev_eval_input.py {VERSION}",
            "m4_ref": args.m4_ref,
            "m4_sha": m4_sha,
            "m3_ref": args.m3_ref,
            "m3_sha": m3_sha,
            "m3_run": args.m3_run,
            "labels_dir": args.labels_dir,
            "notes": [
                f"Arms C and D have analysis_completeness='partial' in M3 {m3_sha[:7]} ({args.m3_run}); they safely expand to DISPATCH_FULL_SUITE for execution and remain complete=False (quarantined in official stie_metrics.py output per P0.2).",
                "Shadow Arm A expands dispatched selected_ids.txt to DISPATCH_FULL_SUITE; shadow metrics evaluate candidate_ids.txt (identical to M4 dynamic-selection) while recording dispatched_count separately.",
                "Execution times are estimated from M4 Docker head junit.xml per-test durations (full_suite_s = sum of selectable per-test durations) until M2 executes selected subsets.",
                "Per-fix single-run Docker overhead (coverage_collection_s, coverage_export_s, db_size_bytes, storage_bytes) is kept separate from M4's 3-repeat paired-timings.csv.",
                "rerun_cost_s and worker_seconds are N/A (unmeasured).",
                "Unstable tests set to [] based on M2's 9 canonical runs (0 observed unstable; 9-run sample limitation applies).",
            ],
        },
        "revisions": revs,
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    print(f"Wrote {len(revs)} revisions ({len(revs[0]['arms'])} arms/benchmarks each) -> {args.out}")

    if args.partial_csv and partial_rows:
        os.makedirs(os.path.dirname(os.path.abspath(args.partial_csv)), exist_ok=True)
        with open(args.partial_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(partial_rows[0].keys()))
            w.writeheader()
            w.writerows(partial_rows)
        print(f"Wrote {len(partial_rows)} quarantined partial-arm descriptive rows -> {args.partial_csv}")


if __name__ == "__main__":
    main()
