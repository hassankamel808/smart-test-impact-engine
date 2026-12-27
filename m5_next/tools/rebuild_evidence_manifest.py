#!/usr/bin/env python3
"""Rebuild m5_next/evidence_v2/integration_baseline_manifest.json with portable LF-normalized hashing (Finding H4)."""
import datetime
import hashlib
import json
import os
import subprocess

STIE_REPO = r"C:\Users\iTECH\stie-m5-upload"
OUT = os.path.join(STIE_REPO, "m5_next", "evidence_v2")
CANONICAL_IMAGE_DIGEST = "sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef"


def git_rev(ref):
    return subprocess.check_output(["git", "-C", STIE_REPO, "rev-parse", ref], text=True).strip()


def hash_portable(path):
    """Hash LF-normalized bytes for UTF-8 text files so Linux and Windows verifiers get identical digests."""
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        raw.decode("utf-8")
        norm = raw.replace(b"\r\n", b"\n")
        return {
            "hash_mode": "lf_normalized_utf8",
            "bytes": len(norm),
            "sha256": hashlib.sha256(norm).hexdigest(),
        }
    except UnicodeDecodeError:
        return {
            "hash_mode": "raw_binary",
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }


def main():
    ev_hashes = []
    for root, _, fns in os.walk(OUT):
        for fn in sorted(fns):
            if fn in ("integration_baseline_manifest.json", ".gitignore"):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, OUT).replace("\\", "/")
            info = hash_portable(fp)
            ev_hashes.append({"path": rel, **info})

    manifest = {
        "schema": "stie-integration-baseline-manifest/1.1.0",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "owner": "M5 (Omar Mohey)",
        "hashing_policy": {
            "text_files": "lf_normalized_utf8 (CRLF normalized to LF before SHA-256 and byte-length calculation so Linux and Windows checkouts produce identical digests)",
            "binary_files": "raw_binary",
            "self_excluded": "integration_baseline_manifest.json",
        },
        "source_commits": {
            "m5_evidence_base": git_rev("HEAD"),
            "main_pr6_m2_selected_runs": git_rev("origin/main"),
            "m2_experiment_import_branch": git_rev("origin/member-2-experiment-import"),
            "m3_update_current_branch": git_rev("origin/m3_update"),
            "m3_historical_branch": git_rev("origin/new_member_3"),
            "m4_review_response_frozen_branch": git_rev("origin/m4-review-response"),
            "black_pinned_baseline": "0aa7ce6926f097d06e348edf89937d3f770b37f1",
        },
        "canonical_docker_image_digest": CANONICAL_IMAGE_DIGEST,
        "schema_versions": {
            "m2_attempt_v1": "1.0.0 (attempt.v1.schema.json; live-validated 7,164/7,164 in test_logs/)",
            "m5_attempt_v2": "2.0.0 (attempt.v2.schema.json, DRAFT pending L-1; live-validated 2,388/2,388 adapted restricted records)",
            "m5_fault_labels": "1.0.0 (fault_labels.schema.json, DRAFT pending M3 & Hassan)",
            "m3_selection_output": "m3-selection/2-draft (live-validated 20/20 against m3-selection.schema.json)",
            "m4_dynamic_selection": "selector v4 (live-validated 10/10 json+provenance against M4 schemas)",
            "m5_eval_input": "stie-eval-input/1.1.0",
            "oracle_overlay_manifest": "stie-oracle-overlay-manifest/1.0.0",
        },
        "tool_versions": {
            "stie_metrics.py": "1.1.0 (31 metric tests + 6 oracle tests = 37/37 logged in test_logs/metrics_and_oracle_pytest.log)",
            "validate_oracle_replay.py": "2.0.0 (strict meta.json, image, restriction, inventory, overlay SHA-256, exit code, and fatal duplicate-ID authentication)",
            "build_5rev_eval_input.py": "1.1.0",
            "audit_m3_m4_crosswalk.py": "1.1.0",
            "validate_live_handoffs.py": "1.1.0 (schema + Finding C2 execution-safety invariants)",
            "stage_d_to_eval_input.py": "1.1.0",
            "stage_d_reconcile.py": "1.1.0",
            "unstable_tests.py": "1.0.0",
            "bugsinpy_correct.py": "re-run against committed raw logs in evidence_v2/bugsinpy/raw/",
        },
        "artifact_status": {
            "m2_canonical_restricted_007_009": "VERIFIED (793 pass, 3 skip, 0 observed unstable in 3 restricted repeats; 7,164/7,164 v1 + 2,388/2,388 v2 logged; independent Docker archive load verified)",
            "m4_five_fix_parent_snapshots": "FROZEN by M4 (origin/m4-review-response @ 1bbf2cc); formal Hassan PR approval PENDING; cached-helper alias/callback/dynamic-dispatch blind spot documented",
            "m3_ad_five_fix_outputs": "AUDITED READ-ONLY (origin/m3_update @ a5f4cd7, run 20261225-182416): 20/20 schema + 20/20 execution-safety pass (plan_execution fixed: A/C/D emit DISPATCH_FULL_SUITE + full head inventory; B emits DISPATCH_SELECTION); 100% M3/M4 symbol & reason crosswalk; Arms C & D remain QUARANTINED (analysis_completeness=partial) in official metrics; awaiting M3 contract sign-off & clean merge PR",
            "common_test_oracle_replay": "SPEC v2.0.0 reconciled with M2 run_restricted.sh/stage_revision.sh (Method A staged-in-/out + Method B derived image); validator v2.0.0 hardened; awaiting Hassan L-8 & M2 execution",
            "legacy_stage_d_windows_pilot": "QUARANTINED_SUPPLEMENTARY (11 one-replay labels; NOT canonical oracle; 292+62=354 and 328+204=532 independently verified)",
            "bugsinpy_pilot": "VERIFIED_SUPPLEMENTARY (raw attempt JSONs + 66 trigger logs committed in evidence_v2/bugsinpy/raw/; Bug 12 & 16 black.py exception frames verified; _black_version.py workaround disclosed)",
            "integrated_ad_metrics": "PRE-ORACLE FIVE-REVISION PIPELINE RUN (Arms A/B + M4 benchmarks computed with estimated JUnit durations; Arms C/D quarantined; recall N/A pending Step 6/7)",
            "joint_miss_review": "NOT STARTED (tooling ready; blocked on canonical oracle labels & M3 dispatch closure)",
            "m1_cli_html_handoff": "PENDING formal M1 assignment & Step 16 (5/5 M5->M1 consumer schema checks logged)",
        },
        "evidence_v2_file_count": len(ev_hashes),
        "evidence_v2_files": ev_hashes,
    }
    out_p = os.path.join(OUT, "integration_baseline_manifest.json")
    with open(out_p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2)
    print(f"Wrote portable manifest ({len(ev_hashes)} hashed artifacts, lf_normalized_utf8) -> {out_p}")


if __name__ == "__main__":
    main()
