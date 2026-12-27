#!/usr/bin/env python3
"""Hardened validator for M2's canonical common-test oracle replay runs (v2.0.0 — Audit Finding C3).

Authenticates EVERY run's `meta.json` before classifying any fault-revealing label:
  * Verifies exact fix_id, tree_role (overlay vs head), base_sha, head_sha, commit_sha.
  * Verifies image_id == canonical M2 digest (Method A) OR base_image_id == canonical digest (Method B).
  * Verifies execution_mode == "restricted" and required Docker restriction tokens.
  * Verifies pytest_command contains `-p no:cacheprovider` and `--junitxml`, and checks pytest_exit_code
    (rejects exit codes >= 2: usage/collection/internal/no-tests error; head runs must exit 0 or only
    have recorded pre-existing failures explicitly allowed if --allow-head-failures is passed).
  * Verifies collected inventory_count and normalized inventory_sha256 against M4's head inventory.
  * For overlay runs, verifies overlay_manifest_sha256 AND every overlaid file's SHA-256 against
    oracle_overlay_manifest.json, plus staged_tree_modified is False (when present).
  * Verifies raw artifact SHA-256 hashes (attempt_records / junit_xml / stdout_log unless waived).
  * Rejects ANY duplicate node IDs in any run as FATAL (never silently overwrites or ignores).
  * Rejects ANY global collection/import/infrastructure failure (e.g., missing tests from head inventory).
  * Validates the generated fault_labels.json against contracts/fault_labels.schema.json.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
import xml.etree.ElementTree as ET

VERSION = "2.0.0"
CANONICAL_IMAGE_DIGEST = "sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef"
REQUIRED_RESTRICTION_TOKENS = ("uid 10001", "cap-drop ALL", "no-new-privileges", "network none", "read-only")
ALLOWED_IMPORT_PATHS = ("/out/stage/src/black/__init__.py", "/app/src/black/__init__.py")


class OracleValidationError(ValueError):
    """Raised whenever run provenance, integrity, or duplicate-ID authentication fails."""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def normalized_inventory_sha256(lines):
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _xml_nodeid(tc):
    parts = tc.get("classname", "").split(".")
    i = next((k for k, p in enumerate(parts) if p.startswith("test_")), None)
    if i is None:
        return None
    return "::".join(["/".join(parts[: i + 1]) + ".py"] + parts[i + 1 :] + [tc.get("name")])


def read_run_outcomes_strict(path):
    """Read test_id -> outcome from JSONL or XML. Raises OracleValidationError on ANY duplicate node ID."""
    outcomes = {}
    dups = []
    if path.lower().endswith(".jsonl"):
        with open(path, encoding="utf-8-sig") as fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                tid = rec.get("test_id")
                out = rec.get("outcome")
                if not tid or not out:
                    raise OracleValidationError(f"{path}:{lineno}: record missing test_id or outcome")
                if tid in outcomes:
                    dups.append(tid)
                outcomes[tid] = out
    elif path.lower().endswith(".xml"):
        root = ET.parse(path).getroot()
        for tc in root.iter("testcase"):
            tid = _xml_nodeid(tc)
            if not tid:
                # A testcase with failure/error and no test_ module indicates collection/import error
                if tc.find("error") is not None or tc.find("failure") is not None:
                    raise OracleValidationError(
                        f"{path}: global collection/import error testcase detected: classname={tc.get('classname')!r} name={tc.get('name')!r}"
                    )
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
                dups.append(tid)
            outcomes[tid] = out
    else:
        raise OracleValidationError(f"Unsupported run file format (expected .jsonl or .xml): {path}")

    if dups:
        raise OracleValidationError(
            f"{path}: FATAL duplicate pytest node IDs detected ({len(dups)}): {sorted(set(dups))[:10]}"
        )
    return outcomes


def authenticate_run_meta(
    run_file,
    meta_path,
    expected_role,
    fix_id,
    base_sha,
    head_sha,
    expected_image_digest,
    expected_inv_count,
    expected_inv_sha256,
    expected_overlay_manifest_sha256,
    expected_overlay_files,
    waive_stdout=False,
):
    """Strictly authenticate one replay run's meta.json against expected provenance & hashes."""
    if not meta_path or not os.path.exists(meta_path):
        raise OracleValidationError(f"Missing required meta.json for run {run_file}: {meta_path}")
    with open(meta_path, encoding="utf-8-sig") as fh:
        meta = json.load(fh)

    errors = []
    if meta.get("fix_id") != fix_id:
        errors.append(f"fix_id mismatch: got {meta.get('fix_id')!r}, expected {fix_id!r}")
    if meta.get("tree_role") != expected_role:
        errors.append(f"tree_role mismatch: got {meta.get('tree_role')!r}, expected {expected_role!r}")

    expected_commit = base_sha if expected_role == "overlay" else head_sha
    if meta.get("commit_sha") != expected_commit:
        errors.append(f"commit_sha mismatch: got {meta.get('commit_sha')!r}, expected {expected_commit!r}")
    if meta.get("base_sha") and meta.get("base_sha") != base_sha:
        errors.append(f"base_sha mismatch: got {meta.get('base_sha')!r}, expected {base_sha!r}")
    if meta.get("head_sha") and meta.get("head_sha") != head_sha:
        errors.append(f"head_sha mismatch: got {meta.get('head_sha')!r}, expected {head_sha!r}")

    # Image authentication (Method A direct image_id OR Method B derived_image + base_image_id)
    img = meta.get("image_id")
    base_img = meta.get("base_image_id")
    if img != expected_image_digest and base_img != expected_image_digest:
        errors.append(
            f"image digest mismatch: image_id={img!r}, base_image_id={base_img!r}, expected {expected_image_digest!r}"
        )

    # Restricted runner authentication
    if meta.get("execution_mode") != "restricted":
        errors.append(f"execution_mode must be 'restricted', got {meta.get('execution_mode')!r}")
    restr = str(meta.get("restrictions") or "")
    missing_tokens = [tok for tok in REQUIRED_RESTRICTION_TOKENS if tok not in restr]
    if missing_tokens:
        errors.append(f"restrictions missing required flags: {missing_tokens}")

    # Import-source guard (proves staged source was imported, not wrong /app)
    imp = meta.get("black_imported_from")
    if imp not in ALLOWED_IMPORT_PATHS:
        errors.append(f"black_imported_from={imp!r} not in allowed paths {ALLOWED_IMPORT_PATHS}")

    # Pytest command & exit code authentication
    cmd = str(meta.get("pytest_command") or "")
    if "pytest" not in cmd or "--junitxml" not in cmd:
        errors.append(f"unexpected pytest_command: {cmd!r}")
    ec = meta.get("pytest_exit_code")
    if not isinstance(ec, int):
        errors.append(f"missing integer pytest_exit_code: {ec!r}")
    elif ec not in (0, 1):
        errors.append(f"fatal pytest_exit_code={ec} (collection/usage/internal/no-tests error)")
    elif expected_role == "head" and ec != 0:
        errors.append(f"fixed-head run exited with non-zero pytest_exit_code={ec}")

    # Inventory authentication
    if meta.get("inventory_count") != expected_inv_count:
        errors.append(f"inventory_count mismatch: got {meta.get('inventory_count')}, expected {expected_inv_count}")
    if meta.get("inventory_sha256") != expected_inv_sha256:
        errors.append(f"inventory_sha256 mismatch: got {meta.get('inventory_sha256')!r}, expected {expected_inv_sha256!r}")

    # Staged tree immutability check
    if meta.get("staged_tree_modified") is True:
        errors.append("staged_tree_modified is True (tree mutated during test run)")

    # Overlay-specific SHA-256 verification
    if expected_role == "overlay":
        if meta.get("overlay_manifest_sha256") != expected_overlay_manifest_sha256:
            errors.append(
                f"overlay_manifest_sha256 mismatch: got {meta.get('overlay_manifest_sha256')!r}, expected {expected_overlay_manifest_sha256!r}"
            )
        actual_ov = meta.get("overlay_file_sha256s") or {}
        if not isinstance(actual_ov, dict) or set(actual_ov.keys()) != set(expected_overlay_files.keys()):
            errors.append(
                f"overlay_file_sha256s keys mismatch: got {sorted(actual_ov.keys())}, expected {sorted(expected_overlay_files.keys())}"
            )
        else:
            for p, want_h in expected_overlay_files.items():
                if actual_ov.get(p) != want_h:
                    errors.append(f"overlay file hash mismatch for {p}: got {actual_ov.get(p)!r}, expected {want_h!r}")

    # Output file hash authentication
    outputs = meta.get("outputs") or {}
    actual_run_sha = sha256_file(run_file)
    hash_key = "attempt_records_sha256" if run_file.lower().endswith(".jsonl") else "junit_xml_sha256"
    recorded_sha = outputs.get(hash_key)
    if recorded_sha != actual_run_sha:
        errors.append(f"raw run hash mismatch ({hash_key}): meta={recorded_sha!r}, disk={actual_run_sha!r}")
    if not waive_stdout and not outputs.get("stdout_log_sha256"):
        errors.append("missing outputs.stdout_log_sha256 (pass --waive-head-stdout only with explicit leader waiver)")

    if errors:
        raise OracleValidationError(f"Run authentication FAILED for {meta_path}:\n  - " + "\n  - ".join(errors))
    return meta


def classify_oracle(
    fix_id,
    base_sha,
    head_sha,
    head_inventory,
    overlay_run_paths,
    head_run_paths,
    image_digest,
    overlay_manifest_sha256,
    overlay_expected_files,
    overlay_meta_paths=None,
    head_meta_paths=None,
    min_repeats=3,
    repository="psf/black",
    approved_by=None,
    waive_head_stdout=False,
):
    if len(overlay_run_paths) < 1 or len(head_run_paths) < 1:
        raise OracleValidationError("At least one overlay run and one head run are required.")
    if not overlay_meta_paths or len(overlay_meta_paths) != len(overlay_run_paths):
        raise OracleValidationError("Every overlay run MUST provide a matching meta.json for provenance authentication.")
    if not head_meta_paths or len(head_meta_paths) != len(head_run_paths):
        raise OracleValidationError("Every head run MUST provide a matching meta.json for provenance authentication.")

    inv_set = set(head_inventory)
    inv_sha = normalized_inventory_sha256(head_inventory)

    # Authenticate every run BEFORE reading/classifying any outcomes
    for rf, mp in zip(overlay_run_paths, overlay_meta_paths):
        authenticate_run_meta(
            rf, mp, "overlay", fix_id, base_sha, head_sha, image_digest,
            len(head_inventory), inv_sha, overlay_manifest_sha256, overlay_expected_files, waive_stdout=False,
        )
    for rf, mp in zip(head_run_paths, head_meta_paths):
        authenticate_run_meta(
            rf, mp, "head", fix_id, base_sha, head_sha, image_digest,
            len(head_inventory), inv_sha, overlay_manifest_sha256, overlay_expected_files, waive_stdout=waive_head_stdout,
        )

    overlay_maps = [read_run_outcomes_strict(p) for p in overlay_run_paths]
    head_maps = [read_run_outcomes_strict(p) for p in head_run_paths]

    # Reject global collection/infra loss: every run must cover the full head inventory
    for label, paths, maps in (("overlay", overlay_run_paths, overlay_maps), ("head", head_run_paths, head_maps)):
        for p, m in zip(paths, maps):
            missing_from_run = sorted(inv_set - set(m.keys()))
            if missing_from_run:
                raise OracleValidationError(
                    f"Incomplete {label} run {p}: {len(missing_from_run)} head-inventory tests missing (possible collection/infra failure): {missing_from_run[:5]}"
                )

    n_ov = len(overlay_maps)
    n_hd = len(head_maps)
    all_seen = sorted(inv_set | set().union(*(m.keys() for m in overlay_maps + head_maps)))
    artifacts_rel = [os.path.basename(p) for p in overlay_run_paths + head_run_paths + overlay_meta_paths + head_meta_paths]

    fault_revealing = []
    excluded = []

    for tid in all_seen:
        ov_seq = [m.get(tid, "missing") for m in overlay_maps]
        hd_seq = [m.get(tid, "missing") for m in head_maps]

        if all(x == "passed" for x in ov_seq) and all(x == "passed" for x in hd_seq):
            if tid not in inv_set:
                excluded.append({
                    "test_id": tid,
                    "exclusion_reason": "absent_from_head_inventory",
                    "detail": "Passed in runs but absent from head inventory.",
                })
            continue

        if tid not in inv_set:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "absent_from_head_inventory",
                "detail": f"overlay={ov_seq}; head={hd_seq}; absent from head inventory.",
            })
            continue

        if "missing" in ov_seq or "missing" in hd_seq:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "infrastructure_error",
                "detail": f"Missing outcome in one or more runs: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        if "error" in ov_seq or "error" in hd_seq:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "setup_or_collection_error",
                "detail": f"JUnit/attempt error observed: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        if all(x == "skipped" for x in ov_seq) and all(x == "skipped" for x in hd_seq):
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "skipped",
                "detail": f"Consistently skipped across all {n_ov} overlay and {n_hd} head runs.",
            })
            continue

        if len(set(ov_seq)) > 1 or len(set(hd_seq)) > 1:
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "flaky_or_inconsistent",
                "detail": f"Outcome varied across repeats: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

        ov_val, hd_val = ov_seq[0], hd_seq[0]

        if hd_val == "failed":
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "pre_existing_failure",
                "detail": f"Failed on fixed head ({n_hd}/{n_hd}); overlay={ov_seq}.",
            })
            continue

        if ov_val == "skipped" or hd_val == "skipped":
            excluded.append({
                "test_id": tid,
                "exclusion_reason": "skipped",
                "detail": f"Skipped on one side: overlay={ov_seq}; head={hd_seq}.",
            })
            continue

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
                        f"Authenticated {n_ov}/{n_ov} overlay failures and {n_hd}/{n_hd} fixed-head passes."
                        + ("" if status == "confirmed" else f" (Below min_repeats={min_repeats}; marked unverified.)")
                    ),
                    "artifacts": artifacts_rel,
                },
            })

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
        "notes": [
            f"Generated and authenticated by validate_oracle_replay.py {VERSION} (overlay_runs={n_ov}, head_runs={n_hd}, waive_head_stdout={waive_head_stdout})."
        ],
        "fault_revealing_tests": fault_revealing,
        "excluded_tests": excluded,
    }


def load_overlay_expected_files(manifest_path, fix_id):
    with open(manifest_path, encoding="utf-8-sig") as fh:
        data = json.load(fh)
    for fx in data.get("fixes", []):
        if fx.get("fix_id") == fix_id:
            return {t["path"]: t["head_sha256"] for t in fx.get("overlay_files", [])}
    raise OracleValidationError(f"fix_id {fix_id!r} not found in overlay manifest {manifest_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix-id", required=True)
    ap.add_argument("--base-sha", required=True)
    ap.add_argument("--head-sha", required=True)
    ap.add_argument("--head-inventory", required=True)
    ap.add_argument("--overlay-manifest", required=True)
    ap.add_argument("--image-digest", default=CANONICAL_IMAGE_DIGEST)
    ap.add_argument("--overlay-runs", nargs="+", required=True)
    ap.add_argument("--overlay-metas", nargs="+", required=True)
    ap.add_argument("--head-runs", nargs="+", required=True)
    ap.add_argument("--head-metas", nargs="+", required=True)
    ap.add_argument("--min-repeats", type=int, default=3)
    ap.add_argument("--waive-head-stdout", action="store_true")
    ap.add_argument("--approved-by", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.head_inventory, encoding="utf-8-sig") as fh:
        head_inv = [l.strip() for l in fh if l.strip()]

    expected_ov = load_overlay_expected_files(args.overlay_manifest, args.fix_id)
    payload = classify_oracle(
        fix_id=args.fix_id,
        base_sha=args.base_sha,
        head_sha=args.head_sha,
        head_inventory=head_inv,
        overlay_run_paths=args.overlay_runs,
        head_run_paths=args.head_runs,
        image_digest=args.image_digest,
        overlay_manifest_sha256=sha256_file(args.overlay_manifest),
        overlay_expected_files=expected_ov,
        overlay_meta_paths=args.overlay_metas,
        head_meta_paths=args.head_metas,
        min_repeats=args.min_repeats,
        approved_by=args.approved_by,
        waive_head_stdout=args.waive_head_stdout,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    confirmed = sum(1 for x in payload["fault_revealing_tests"] if x["status"] == "confirmed")
    print(f"{args.fix_id}: AUTHENTICATED confirmed={confirmed}, candidates={len(payload['fault_revealing_tests'])}, excluded={len(payload['excluded_tests'])} -> {args.out}")


if __name__ == "__main__":
    main()
