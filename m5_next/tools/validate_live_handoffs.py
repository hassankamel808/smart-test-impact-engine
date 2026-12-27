#!/usr/bin/env python3
"""Live cross-member producer/consumer validation across M3 (38ae5d6), M4 (1bbf2cc), and M5->M1 report outputs (Finding H3)."""
import csv
import datetime
import hashlib
import io
import json
import os
import subprocess
import sys

from jsonschema import Draft202012Validator, Draft7Validator

REPO = r"C:\Users\iTECH\stie-m5-upload"
M4_REF = "origin/m4-review-response"
M3_REF = "origin/m3_update"
M3_RUN = "20261224-185541"


def git_rev(ref):
    return subprocess.check_output(["git", "-C", REPO, "rev-parse", ref], text=True).strip()


def git_show(ref, path):
    return subprocess.check_output(["git", "-C", REPO, "show", f"{ref}:{path}"], stderr=subprocess.PIPE)


def make_val(schema_obj):
    if "2020-12" in str(schema_obj.get("$schema", "")):
        return Draft202012Validator(schema_obj)
    return Draft7Validator(schema_obj)


def main():
    m4_sha = git_rev(M4_REF)
    m3_sha = git_rev(M3_REF)
    print(f"timestamp_utc={datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}")
    print(f"m4_ref={M4_REF} ({m4_sha})")
    print(f"m3_ref={M3_REF} ({m3_sha}) run={M3_RUN}")

    fix_rows = list(csv.DictReader(io.StringIO(git_show(M4_REF, "experiments/m4/stage-d-handoff/fix_shas.csv").decode("utf-8-sig"))))
    m4_sel_schema = json.loads(git_show(M4_REF, "experiments/m4/dynamic-selection/dynamic-selection.schema.json").decode("utf-8"))
    m4_prov_schema = json.loads(git_show(M4_REF, "experiments/m4/dynamic-selection/dynamic-selection-provenance.schema.json").decode("utf-8"))
    m3_sel_schema = json.loads(git_show(M3_REF, "contracts/m3-selection.schema.json").decode("utf-8"))

    v_m4_sel = make_val(m4_sel_schema)
    v_m4_prov = make_val(m4_prov_schema)
    v_m3_sel = make_val(m3_sel_schema)

    m4_ok = m4_err = 0
    m3_ok = m3_err = 0

    for fr in fix_rows:
        fid = fr["fix_id"]
        for kind, path, val in (
            ("m4_dyn", f"experiments/m4/dynamic-selection/{fid}.json", v_m4_sel),
            ("m4_prov", f"experiments/m4/dynamic-selection/{fid}.provenance.json", v_m4_prov),
        ):
            raw = git_show(M4_REF, path)
            errs = list(val.iter_errors(json.loads(raw.decode("utf-8"))))
            sha = hashlib.sha256(raw).hexdigest()[:16]
            if errs:
                m4_err += 1
                print(f"  [FAIL] {kind} {fid} ({sha}): {errs[0].message}")
            else:
                m4_ok += 1
                print(f"  [PASS] {kind} {fid} ({sha})")

        for arm in ("A", "B", "C", "D"):
            path = f"experiments/m3/evaluation/{M3_RUN}/{fid}/arm_{arm}/hybrid_results.json"
            raw = git_show(M3_REF, path)
            errs = list(v_m3_sel.iter_errors(json.loads(raw.decode("utf-8"))))
            sha = hashlib.sha256(raw).hexdigest()[:16]
            if errs:
                m3_err += 1
                print(f"  [FAIL] m3_sel {fid} arm_{arm} ({sha}): {errs[0].message}")
            else:
                m3_ok += 1
                print(f"  [PASS] m3_sel {fid} arm_{arm} ({sha})")

    # Validate M5 -> M1 consumer report package (pre-oracle 5-rev output files)
    m5_dir = os.path.join(REPO, "m5_next", "evidence_v2", "integrated_5rev_pre_oracle")
    m1_required = {
        "integrated_metrics.csv": {"revision_id", "arm", "mode", "status", "universe_size", "selected_count", "test_reduction", "duration_weighted_reduction", "na_reasons"},
        "arm_summary.csv": {"arm", "revisions_total", "revisions_computed", "test_reduction_median", "duration_weighted_reduction_median", "test_level_recall_micro"},
        "paired_comparisons.csv": {"comparison", "revisions_paired", "test_reduction_diff_median"},
        "misses_prefill.csv": {"revision_id", "base_sha", "head_sha", "test_id", "arm"},
    }
    m1_ok = m1_err = 0
    for fn, req_cols in m1_required.items():
        fp = os.path.join(m5_dir, fn)
        with open(fp, encoding="utf-8-sig") as fh:
            hdr = set(next(csv.reader(fh)))
        miss = sorted(req_cols - hdr)
        if miss:
            m1_err += 1
            print(f"  [FAIL] m5_to_m1 {fn}: missing columns {miss}")
        else:
            m1_ok += 1
            print(f"  [PASS] m5_to_m1 {fn} (all {len(req_cols)} required consumer columns present)")

    with open(os.path.join(m5_dir, "metrics_run.json"), encoding="utf-8") as fh:
        mr = json.load(fh)
    assert mr.get("input_sha256") and mr.get("tool", "").startswith("stie_metrics.py 1.1.0")
    m1_ok += 1
    print(f"  [PASS] m5_to_m1 metrics_run.json (tool={mr['tool']}, input_sha256={mr['input_sha256'][:16]}...)")

    print(f"\nSUMMARY: M4={m4_ok}/{m4_ok+m4_err} valid, M3={m3_ok}/{m3_ok+m3_err} valid, M5->M1 consumer contract={m1_ok}/{m1_ok+m1_err} valid")
    sys.exit(0 if (m4_err == 0 and m3_err == 0 and m1_err == 0) else 1)


if __name__ == "__main__":
    main()
