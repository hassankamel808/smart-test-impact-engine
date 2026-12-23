#!/usr/bin/env python3
"""Re-classify the BugsInPy pilot at TRIGGER-TEST level, from the raw attempt JSONs and per-command logs.

  python bugsinpy_correct.py --results artifacts\\bugsinpy_pilot --out corrected

Reads (never modifies):  <results>/attempt-<project>-<bug>.json  and  <results>/logs/<project>-<bug>/trigger_v<V>_r<R>_c<C>.log
Writes: bugsinpy_pilot_corrected.csv   (one row per bug)
        bugsinpy_trigger_status.csv    (one row per trigger test)
        bugsinpy_pilot_corrected.md    (report incl. the workaround limitation)
        bugsinpy_corrections.json      (annotations: original claim, corrected status, sha256 of each original file)

Per-run classes: pass | assertion | product_exception | test_exception | fixture_missing | import_error |
                 environment_error | timeout | unknown
Trigger status:  valid_reproduction | fixture_error | import_error | environment_error | timeout |
                 not_reproduced | fails_on_fixed | inconsistent | other_failure
"""
import argparse
import collections
import csv
import datetime
import glob
import hashlib
import json
import os
import re
import sys

VERSION = "1.0.0"
EXC_RE = re.compile(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt))\b:?\s*(.*)$")
FRAME_RE = re.compile(r'^\s*File "([^"]+)", line (\d+), in (\S+)')
GENUINE = {"assertion", "product_exception"}


def last_exception(text):
    for ln in reversed(text.splitlines()):
        m = EXC_RE.match(ln.strip())
        if m:
            return m.group(1).split(".")[-1], m.group(2).strip()
    return None, ""


def last_traceback_frames(text):
    blocks = text.split("Traceback (most recent call last):")
    frames = []
    if len(blocks) > 1:
        for ln in blocks[-1].splitlines():
            m = FRAME_RE.match(ln)
            if m:
                frames.append((m.group(1).replace("\\", "/"), int(m.group(2)), m.group(3)))
    return frames


def is_library(path):
    return any(x in path for x in ("/lib/python", "site-packages", "/.pyenv/", "/env/lib/", "/usr/lib/"))


def classify_run(rc, text):
    """Return (class, error_type, signature, detail) for one execution of one trigger command."""
    if rc == 0:
        return "pass", None, None, ""
    if rc is None or rc == -9:
        return "timeout", None, "timeout", "no exit code (timed out)"
    etype, msg = last_exception(text)
    frames = last_traceback_frames(text)
    own = [f for f in frames if not is_library(f[0])]
    frame = own[-1] if own else (frames[-1] if frames else None)
    where = f"{os.path.basename(frame[0])}:{frame[2]}" if frame else "unknown"
    detail = f"{etype}: {msg}"[:200] if etype else "no exception line found"
    if etype in ("ImportError", "ModuleNotFoundError"):
        return "import_error", etype, f"{etype}@{msg[:60]}", detail
    if etype in ("FileNotFoundError", "IsADirectoryError", "NotADirectoryError"):
        m = re.search(r"['\"]([^'\"]+)['\"]", msg)
        target = m.group(1).replace("\\", "/") if m else msg[:60]
        cls = "fixture_missing" if ("tests/" in target or "/data/" in target or (frame and "/tests/" in frame[0])) else "environment_error"
        return cls, etype, f"{etype}@{target}", detail
    if etype == "AssertionError":
        return "assertion", etype, f"{etype}@{where}", detail
    if etype in ("MemoryError",):
        return "environment_error", etype, f"{etype}@{where}", detail
    if etype is None:
        return "unknown", None, "unknown", detail
    if frame and "/tests/" in frame[0]:
        return "test_exception", etype, f"{etype}@{where}", detail
    return "product_exception", etype, f"{etype}@{where}", detail


def trigger_status(buggy, fixed):
    bc, fc = [b[0] for b in buggy], [f[0] for f in fixed]
    if bc and all(c in GENUINE for c in bc) and fc and all(c == "pass" for c in fc):
        return "valid_reproduction"
    for cls, name in (("fixture_missing", "fixture_error"), ("import_error", "import_error"),
                      ("environment_error", "environment_error"), ("timeout", "timeout")):
        if cls in bc or cls in fc:
            return name
    if bc and all(c == "pass" for c in bc):
        return "not_reproduced"
    if fc and any(c != "pass" for c in fc):
        return "fails_on_fixed"
    if len(set(bc)) > 1:
        return "inconsistent"
    return "other_failure"


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    files = sorted(glob.glob(os.path.join(a.results, "attempt-*.json")),
                   key=lambda p: int(re.search(r"-(\d+)\.json$", p).group(1)))
    bug_rows, trig_rows, corrections, inputs = [], [], [], []
    for f in files:
        rec = json.load(open(f, encoding="utf-8"))
        b = rec["benchmark"]
        proj, bug = b["project"], b["bug_id"]
        logdir = os.path.join(a.results, "logs", f"{proj}-{bug}")
        inputs.append((os.path.basename(f), sha256(f)))
        runs = rec.get("trigger_runs", [])
        fixup = any(x.get("written") for x in rec.get("fixups", []))
        valid_triggers = []
        for ci, t in enumerate(rec["trigger_tests"]):
            res = {0: [], 1: []}
            for r in sorted(runs, key=lambda r: (r["version"], r["repeat"])):
                rc = r["exit_codes"][ci] if ci < len(r["exit_codes"]) else None
                logp = os.path.join(logdir, f"trigger_v{r['version']}_r{r['repeat']}_c{ci}.log")
                text = open(logp, "rb").read().decode("utf-8", "replace") if os.path.exists(logp) else ""
                cls, et, sig, det = classify_run(rc, text) if (os.path.exists(logp) or rc == 0) else ("unknown", None, "log_missing", f"log not found: {logp}")
                res[r["version"]].append((cls, et, sig, det))
            st = trigger_status(res[0], res[1])
            sigs = sorted({x[2] for x in res[0] if x[2]})
            kinds = sorted({x[0] for x in res[0] if x[0] != "pass"})
            det = next((x[3] for x in res[0] if x[3]), "")
            trig_rows.append({"project": proj, "bug_id": bug, "trigger_test_id": t["pytest_id"], "trigger_command": t["command"],
                              "buggy_runs": ",".join(x[0] for x in res[0]), "fixed_runs": ",".join(x[0] for x in res[1]),
                              "trigger_status": st, "failure_kind_on_buggy": "+".join(kinds), "error_signature": "; ".join(sigs),
                              "detail": det})
            if st == "valid_reproduction":
                valid_triggers.append(t["pytest_id"])
        n_trig = len(rec["trigger_tests"])
        orig = rec["outcome"]["reproduced"]
        bug_status = "reproduced" if valid_triggers else "not_reproduced_at_trigger_level"
        change = ""
        if orig and not valid_triggers:
            change = "original 'reproduced' NOT supported at trigger level"
        elif orig and len(valid_triggers) < n_trig:
            change = f"reproduced, but only {len(valid_triggers)} of {n_trig} trigger tests are valid"
        bug_rows.append({"project": proj, "bug_id": bug, "buggy_commit": (b["buggy_commit"] or "")[:10], "fixed_commit": (b["fixed_commit"] or "")[:10],
                         "original_reproduced": "yes" if orig else "no", "corrected_bug_status": bug_status,
                         "valid_trigger_tests": " ; ".join(valid_triggers), "trigger_tests_total": n_trig,
                         "setup_total_s": rec.get("timings", {}).get("setup_total_s"),
                         "harness_workaround_applied": "yes" if fixup else "no", "change_vs_original": change})
        corrections.append({"attempt_file": os.path.basename(f), "attempt_file_sha256": sha256(f), "original_reproduced": orig,
                            "corrected_bug_status": bug_status, "change": change,
                            "triggers": [{k: r[k] for k in ("trigger_test_id", "trigger_status", "failure_kind_on_buggy", "error_signature")}
                                         for r in trig_rows if r["bug_id"] == bug and r["project"] == proj]})
    def w(name, rows):
        with open(os.path.join(a.out, name), "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["empty"])
            wr.writeheader(); wr.writerows(rows)
    w("bugsinpy_pilot_corrected.csv", bug_rows)
    w("bugsinpy_trigger_status.csv", trig_rows)
    json.dump({"generated_by": f"bugsinpy_correct.py {VERSION}", "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "note": "Original attempt JSONs are unchanged; this file annotates them.", "corrections": corrections},
              open(os.path.join(a.out, "bugsinpy_corrections.json"), "w", encoding="utf-8"), indent=2)

    nvalid = sum(1 for r in bug_rows if r["corrected_bug_status"] == "reproduced")
    by_status = collections.Counter(r["trigger_status"] for r in trig_rows)
    md = ["# BugsInPy pilot - corrected (trigger-level)", "",
          "> **Validity limitation.** Every reproduction below depends on a harness workaround. The original `bugsinpy-compile` run did not create "
          "`_black_version.py` (its editable install of `black` fails), so the runner wrote a one-line `_black_version.py` after compilation. "
          "These are successful reproductions **with a documented harness workaround**, not unmodified BugsInPy installations.", "",
          "> **Scope.** This is a separate, supplementary benchmark: older Black versions, Python 3.8.3, and trigger-specific tests. "
          "Its labels must not be combined with the Stage D full-suite reverse-fix labels as if produced by one protocol.", "",
          "## Result", "",
          f"- Bugs: **{len(bug_rows)}**; bug-level reproduced with at least one valid trigger test: **{nvalid}**",
          f"- Trigger tests: **{len(trig_rows)}**; by status: " + ", ".join(f"{k} {v}" for k, v in sorted(by_status.items())),
          f"- Workaround applied in {sum(1 for r in bug_rows if r['harness_workaround_applied'] == 'yes')} of {len(bug_rows)} attempts", ""]
    chg = [r for r in bug_rows if r["change_vs_original"]]
    md += ["## Corrections to the original pilot register", ""]
    md += [f"- **black-{r['bug_id']}**: {r['change_vs_original']}" for r in chg] or ["- none"]
    md += ["", "## Trigger-level status", "", "| bug | trigger test | buggy runs | fixed runs | status | failure kind | error signature |", "|---|---|---|---|---|---|---|"]
    for r in trig_rows:
        md.append(f"| {r['bug_id']} | {r['trigger_test_id'].split('::')[-1]} | {r['buggy_runs']} | {r['fixed_runs']} | **{r['trigger_status']}** | {r['failure_kind_on_buggy']} | {r['error_signature']} |")
    md += ["", "## Bug-level register", "", "| bug | commits (buggy / fixed) | original | corrected | valid trigger test(s) | setup s |", "|---|---|---|---|---|---|"]
    for r in bug_rows:
        md.append(f"| {r['bug_id']} | {r['buggy_commit']} / {r['fixed_commit']} | {r['original_reproduced']} | {r['corrected_bug_status']} | {r['valid_trigger_tests']} | {r['setup_total_s']} |")
    md += ["", "## Class definitions", "",
           "- **assertion**: the test's own assertion failed (a genuine fault-revealing failure).",
           "- **product_exception**: an exception raised inside Black's code (for example KeyError, ValueError). Genuine, but kept distinct from assertions.",
           "- **fixture_missing**: a test data file is missing (for example `tests/data/...`). A harness/fixture error, never an independently reproduced fault.",
           "- **import_error / environment_error / timeout**: the test could not run properly. Not a fault signal.",
           "- **test_exception**: an exception raised in the test code itself; not counted as valid.",
           "- **valid_reproduction** requires every buggy repeat to be assertion or product_exception **and** every fixed repeat to pass.", "",
           "## Provenance", "",
           f"- Script: `bugsinpy_correct.py` version {VERSION}; command: `python bugsinpy_correct.py {' '.join(sys.argv[1:])}`",
           f"- Generated: {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}",
           "- Input attempt files (sha256, first 16 characters): " + ", ".join(f"{n} {h[:16]}" for n, h in inputs)]
    open(os.path.join(a.out, "bugsinpy_pilot_corrected.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:22]))


if __name__ == "__main__":
    main()
