#!/usr/bin/env python3
"""Convert M2's attempt records (schema 1.0.0, one flat record per test per run) into contract 2.0.0 records.

  python m2_v1_to_v2.py --runs <m2>/artifacts/run-007 <m2>/artifacts/run-008 ... --out records_v2.jsonl
                        [--python 3.12] [--pytest 9.2.0] [--group-total 3]

M2's originals are only READ. Nothing is reinterpreted silently; every field the 2.0.0 contract needs but M2 did not record is
either derived (and listed in `notes`) or set from the explicit arguments above. The original outcome is always kept in x_m2_original_outcome.
Mapping:
  passed  -> passed                           failed -> failed (class assertion if the signature starts with AssertionError, else unknown)
  skipped -> skipped (category from reason)    error  -> failed, class unknown  (M2: a pytest setup, teardown or collection error; never observed in the nine runs; OPEN DECISION)
  missing -> partial (expected test absent from JUnit; completeness partial)   [never a pass]
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

VERSION = "1.0.0"


def sha256_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None


def skip_category(reason):
    r = reason.lower()
    if "xfail" in r:
        return "marker"
    if "windows" in r or "platform" in r or "signal" in r:
        return "platform"
    if "symlink" in r or "privilege" in r or "permission" in r:
        return "permission"
    if "no_jupyter" in r or "optional" in r or "not installed" in r:
        return "optional_dependency"
    if "target version" in r or "python" in r:
        return "runtime_version"
    return "other"


def convert(rec, meta, run_dir, args, now):
    oc = rec["outcome"]
    tid = rec["test_id"]
    sig = rec.get("error_signature", "")
    prefix = re.split(r"[-_]", rec["run_id"])[0]
    out = {
        "schema_version": "2.0.0",
        "attempt_id": f"m2.{rec['run_id']}.{hashlib.sha1(tid.encode()).hexdigest()[:12]}",
        "attempt_number": 1, "previous_attempt_id": None,
        "repeat": {"group_id": f"m2-{prefix}-{rec['commit_sha'][:8]}", "index": rec["repeat_index"], "total": args.group_total},
        "scope": "test",
        "repository": {"name": "psf/black", "url": "https://github.com/psf/black"},
        "revision": {"base_sha": None, "head_sha": rec["commit_sha"], "base_ref": None, "head_ref": None},
        "strategy": {"name": "reference_full", "mode": "full_suite", "arm": None, "fallback_enabled": None, "selector_version": None},
        "test_id": tid,
        "completeness": {"status": "complete", "reason": None, "phases_completed": ["setup", "call", "teardown"]},
        "timing": {"started_at": rec["started_at"], "duration_s": rec["duration_s"]},
        "environment": {"os": "Linux", "os_version": None, "arch": "x86_64", "python": args.python,
                        "tools": {"pytest": args.pytest}, "container_image": meta.get("image_tag"), "image_digest": rec["image_id"],
                        "runner": meta.get("runner") or meta.get("execution_mode"), "workers": max(1, rec["config"]["xdist_workers"])},
        "failure": None, "skip": None,
        "artifacts": [a for a in ({"kind": "junit", "path": os.path.join(run_dir, "junit.xml"), "sha256": sha256_file(os.path.join(run_dir, "junit.xml"))},
                                  {"kind": "other", "path": os.path.join(run_dir, "meta.json"), "sha256": sha256_file(os.path.join(run_dir, "meta.json"))})],
        "provenance": {"produced_by": {"tool": "m2_v1_to_v2.py", "version": VERSION, "command": " ".join(sys.argv)},
                       "input_refs": [os.path.join(run_dir, "attempt_records.jsonl")], "recorded_at": now},
        "notes": ("Converted from M2 schema 1.0.0 (original unchanged). Derived, not recorded by M2: repository, base_sha=null, strategy=reference_full, "
                  "attempt_number=1, os/arch from the Docker platform, python/pytest from arguments. started_at is the SUITE start, not the per-test start."),
        "x_m2_original_outcome": oc, "x_m2_run_id": rec["run_id"],
    }
    for a in out["artifacts"]:
        if a["sha256"] is None:
            a["sha256"] = None
    if oc == "passed":
        out["outcome"] = "passed"
    elif oc == "skipped":
        out["outcome"] = "skipped"
        reason = rec.get("skip_reason") or "(no reason recorded)"
        out["skip"] = {"reason": reason, "category": skip_category(reason)}
    elif oc in ("failed", "error"):
        out["outcome"] = "failed"
        etype = sig.split(":")[0] if ":" in sig else None
        out["failure"] = {"class": "assertion" if (etype or "").startswith("AssertionError") else "unknown", "error_type": etype,
                          "error_signature": sig or "unknown", "message_excerpt": sig[:500] or None}
    elif oc == "missing":
        out["outcome"] = "partial"
        out["completeness"] = {"status": "partial", "reason": "expected test has no JUnit testcase (M2 outcome 'missing')", "phases_completed": []}
        out["timing"]["duration_s"] = None
    else:
        raise ValueError(f"unmapped M2 outcome {oc!r} in {tid}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="run folders containing attempt_records.jsonl and meta.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--python", default="3.12.16", help="from M2 (implied by image_id), not in the records")
    ap.add_argument("--pytest", default="9.2.0")
    ap.add_argument("--group-total", type=int, default=3)
    a = ap.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = 0
    with open(a.out, "w", encoding="utf-8") as fo:
        for rd in a.runs:
            meta_p = os.path.join(rd, "meta.json")
            meta = json.load(open(meta_p, encoding="utf-8")) if os.path.exists(meta_p) else {}
            for ln in open(os.path.join(rd, "attempt_records.jsonl"), encoding="utf-8"):
                if ln.strip():
                    fo.write(json.dumps(convert(json.loads(ln), meta, rd, a, now)) + "\n")
                    n += 1
    print(f"{n} records written to {a.out}")


if __name__ == "__main__":
    main()
