#!/usr/bin/env python3
"""Validate M2's canonical common-test oracle replay runs and generate M5 fault-label ledgers (Step 7).

Supports M2's v1.0.0 `attempt_records.jsonl` files OR JUnit XML files (auto-detected by extension).

Example:
  python validate_oracle_replay.py \
    --fix-id fix-5666 \
    --base-sha a2673740565ec4c29a265c74ea93a2e6da2db79b \
    --head-sha 4799e3405c070545855722647cbc965eb527b41e \
    --head-inventory experiments/m4/revision-data/inventories/4799e3405c070545855722647cbc965eb527b41e.txt \
    --overlay-manifest m5_next/evidence_v2/oracle_spec/oracle_overlay_manifest.json \
    --image-digest sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef \
    --overlay-runs oracle-fix-5666-overlay-r1/attempt_records.jsonl ... \
    --head-runs oracle-fix-5666-head-r1/attempt_records.jsonl ... \
    --out out_dir/fix-5666_fault_labels.json \
    [--approved-by "Omar Mohey (M5)"]

Fault-label rule (ORACLE_REPLAY_SPEC.md):
 * Confirmed fault-revealing iff:
   - test_id is in head_inventory
   - outcome == "failed" (JUnit <failure>, NOT <error>) on ALL overlay runs (>= min_repeats, default 3)
   - outcome == "passed" on ALL fixed-head runs (>= min_repeats, default 3)
   - zero setup/collection/infrastructure errors or inconsistent outcomes across repeats
 * Every non-passing/anomalous test is classified explicitly under excluded_tests.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET

VERSION = "1.0.0"
OUTCOME_SEVERITY = {"missing": 5, "error": 4, "failed": 3, "passed": 2, "skipped": 1}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _xml_nodeid(tc):
    parts = tc.get("classname", "").split(".")
    i = next((k for k, p in enumerate(parts) if p.startswith("test_")), None)
    if i is None:
        return None
    return "::".join(["/".join(parts[: i + 1]) + ".py"] + parts[i + 1 :] + [tc.get("name")])


def read_run_outcomes(path):
    """Read test_id -> outcome from M2 JSONL or JUnit XML. Worst outcome wins on duplicate IDs."""
    outcomes = {}
    dups = set()
    if path.lower().endswith(".jsonl"):
        with open(path, encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                tid = rec.get("test_id")
                out = rec.get("outcome")
                if not tid:
                    continue
                if tid in outcomes:
                    dups.add(tid)
                    if OUTCOME_SEVERITY.get(out, 0) > OUTCOME_SEVERITY.get(outcomes[tid], 0):
                        outcomes[tid] = out
                else:
                    outcomes[tid] = out
    elif path.lower().endswith(".xml"):
        for tc in ET.parse(path).getroot().iter("testcase"):
            tid = _xml_nodeid(tc)
            if not tid:
                continue
            if tc.find("error") is not None:
                out = "error"
            elif tc.find("failure") is not None:
                out = "failed"
            elif tc.find("skipped") is not None:
                out = "skipped"
            else:
                out = "passed"
            if tid in outcomes:
                dups.add(tid)
                if OUTCOME_SEVERITY.get(out, 0) > OUTCOME_SEVERITY.get(outcomes[tid], 0):
                    outcomes[tid] = out
            else:
                outcomes[tid] = out
    else:
        raise ValueError(f"Unsupported run file format (expected .jsonl or .xml): {path}")
    return outcomes, sorted(dups)


def classify_oracle(
    fix_id,
    base_sha,
    head_sha,
    head_inventory,
    overlay_run_paths,
    head_run_paths,
    image_digest,
    overlay_manifest_sha256,
    min_repeats=3,
    repository="psf/black",
    approved_by=None,
):
    inv_set = set(head_inventory)
    overlay_maps = []
    head_maps = []
    duplicate_notes = []

    for p in overlay_run_paths:
        m, dups = read_run_outcomes(p)
        overlay_maps.append(m)
        if dups:
            duplicate_notes.append(f"overlay {os.path.basename(p)}: {len(dups)} duplicate IDs")
    for p in head_run_paths:
        m, dups = read_run_outcomes(p)
        head_maps.append(m)
        if dups:
            duplicate_notes.append(f"head {os.path.basename(p)}: {len(dups)} duplicate IDs")

    n_ov = len(overlay_maps)
    n_hd = len(head_maps)
    all_seen = sorted(inv_set | set().union(*(m.keys() for m in overlay_maps + head_maps)))
    artifacts_rel = [os.path.basename(p) for p in overlay_run_paths + head_run_paths]

    fault_revealing = []
    excluded = []

    for tid in all_seen:
        ov_seq = [m.get(tid, "missing") for m in overlay_maps]
        hd_seq = [m.get(tid, "missing") for m in head_maps]

        # Normal passing test on both sides
        if all(x == "passed" for x in ov_seq) and all(x == "passed" for x in hd_seq):
            if tid not in inv_set:
                excluded.append({
                    "test_id": tid,
                    "exclusion_reason": "absent_from_head_inventory",
                    "detail": "Passed in runs but not present in matching head inventory.",
                })
            continue

        # Absent from head inventory (never eligible as a canonical label)
        if tid not in inv_set:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "absent_from_head_inventory",
                "detail": f"overlay={ov_seq}; head={hd_seq}; absent from head inventory.",
            })
            continue

        # Infrastructure / missing outcomes
        if "missing" in ov_seq or "missing" in hd_seq:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "infrastructure_error",
                "detail": f"Missing outcome in one or more runs: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        # Setup / collection / teardown errors
        if "error" in ov_seq or "error" in hd_seq:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "setup_or_collection_error",
                "detail": f"JUnit/attempt error observed: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        # Skipped tests
        if all(x == "skipped" for x in ov_seq) and all(x == "skipped" for x in hd_seq):
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "skipped",
                "detail": f"Consistently skipped across all {n_ov} overlay and {n_hd} head runs.",
            })
            continue

        # Flaky / inconsistent within either side
        if len(set(ov_seq)) > 1 or len(set(hd_seq)) > 1:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "flaky_or_inconsistent",
                "detail": f"Outcome varied across repeats: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        ov_val, hd_val = ov_seq[0], hd_seq[0]

        # Pre-existing failure (fails on fixed head too)
        if hd_val == "failed":
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "pre_existing_failure",
                "detail": f"Failed on fixed head ({n_hd}/{n_hd}); overlay={ov_seq}.",
            })
            continue

        # Skipped on one side only
        if ov_val == "skipped" or hd_val == "skipped":
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "skipped",
                "detail": f"Skipped on one side: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        # Candidate fault-revealing: failed on all overlay runs AND passed on all head runs
        if ov_val == "failed" and hd_val == "passed":
            status = "confirmed" if (n_ov >= min_repeats and n_hd >= min_repeats) else "unverified"
            fault_revealing.append({
                "test_id": tid,
                "status": status,
                "evidence": {
                    "method": "common_test_overlay_replay",
                    "overlay_fail_count": n_ov,
                    "overlay_runs": n_ov,
                    "head_pass_count": n_hd,
                    "head_runs": n_hd,
                    "result": (
                        f"Failed on {n_ov}/{n_ov} overlay runs and passed on {n_hd}/{n_hd} fixed-head runs."
                        + ("" if status == "confirmed" else f" (Below min_repeats={min_repeats}; marked unverified.)")
                    ),
                    "artifacts": artifacts_rel,
                },
            })

    notes = [f"Generated by validate_oracle_replay.py {VERSION}; overlay_runs={n_ov}, head_runs={n_hd}."]
    notes.extend(duplicate_notes)
    return {
        "schema_version": "1.0.0",
        "repository": repository,
        "fix_id": fix_id,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "oracle_method": "common_test_overlay_replay",
        "image_digest": image_digest,
        "repeats_required": min_repeats,
        "overlay_manifest_sha256": overlay_manifest_sha256,
        "approved_by": approved_by,
        "approved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds") if approved_by else None,
        "notes": notes,
        "fault_revealing_tests": fault_revealing,
        "excluded_tests": excluded,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix-id", required=True)
    ap.add_argument("--base-sha", required=True)
    ap.add_argument("--head-sha", required=True)
    ap.add_argument("--head-inventory", required=True)
    ap.add_argument("--overlay-manifest", required=True)
    ap.add_argument("--image-digest", required=True)
    ap.add_argument("--overlay-runs", nargs="+", required=True)
    ap.add_argument("--head-runs", nargs="+", required=True)
    ap.add_argument("--min-repeats", type=int, default=3)
    ap.add_argument("--approved-by", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.head_inventory, encoding="utf-8-sig") as fh:
        head_inv = [l.strip() for l in fh if l.strip()]

    payload = classify_oracle(
        fix_id=args.fix_id,
        base_sha=args.base_sha,
        head_sha=args.head_sha,
        head_inventory=head_inv,
        overlay_run_paths=args.overlay_runs,
        head_run_paths=args.head_runs,
        image_digest=args.image_digest,
        overlay_manifest_sha256=sha256_file(args.overlay_manifest),
        min_repeats=args.min_repeats,
        approved_by=args.approved_by,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    confirmed = sum(1 for x in payload["fault_revealing_tests"] if x["status"] == "confirmed")
    print(f"{args.fix_id}: confirmed={confirmed}, total_candidates={len(payload['fault_revealing_tests'])}, excluded={len(payload['excluded_tests'])} -> {args.out}")


if __name__ == "__main__":
    main()
