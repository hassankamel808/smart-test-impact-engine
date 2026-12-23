#!/usr/bin/env python3
"""Classify tests from repeated runs (JUnit XML) and compare two sets of runs (e.g. Windows vs canonical).

  python unstable_tests.py classify --runs r1.xml r2.xml r3.xml --out out_dir [--label canonical] [--expected-runs 3]
  python unstable_tests.py compare  --a-runs w1.xml w2.xml w3.xml --b-runs c1.xml c2.xml c3.xml --out out_dir [--a-label windows --b-label canonical]

Classes per test (never merged silently):
  consistently_passing | consistently_skipped (with reason) | consistently_failing | consistently_erroring |
  unstable (outcome changes across runs) | infrastructure_failure | incomplete_or_missing (absent from some runs; NEVER a pass)
Outputs: per_test_repeated_runs.csv, unstable_tests.csv, repeat_summary.md   (compare: environment_comparison.csv/.md)
"""
import argparse
import collections
import csv
import datetime
import os
import re
import statistics
import sys
import xml.etree.ElementTree as ET

VERSION = "1.0.0"
INFRA_DEFAULT = r"timeout|timed out|ConnectionError|Connection refused|No space left|MemoryError|\[Errno (24|28)\]|Too many open files"


def nodeid(tc):
    parts = tc.get("classname", "").split(".")
    i = next((k for k, p in enumerate(parts) if p.startswith("test_")), None)
    if i is None:
        return None
    return "::".join(["/".join(parts[: i + 1]) + ".py"] + parts[i + 1:] + [tc.get("name")])


def read_run(path):
    out = {}
    for tc in ET.parse(path).getroot().iter("testcase"):
        n = nodeid(tc)
        if n is None:
            continue
        dur = float(tc.get("time") or 0)
        sk, fl, er = tc.find("skipped"), tc.find("failure"), tc.find("error")
        if fl is not None:
            out[n] = ("failed", dur, (fl.get("message") or "") + (fl.text or "")[:300])
        elif er is not None:
            out[n] = ("error", dur, (er.get("message") or "") + (er.text or "")[:300])
        elif sk is not None:
            out[n] = ("skipped", dur, sk.get("message") or "")
        else:
            out[n] = ("passed", dur, "")
    return out


def read_records(path):
    """M2 attempt_records.jsonl (schema 1.0.0). 'missing' records are left OUT of the run, so the test is reported as
    incomplete_or_missing and never as a pass."""
    import json
    out = {}
    for ln in open(path, encoding="utf-8-sig"):
        if not ln.strip():
            continue
        r = json.loads(ln)
        o = r["outcome"]
        if o == "missing":
            continue
        out[r["test_id"]] = ({"error": "error"}.get(o, o), float(r["duration_s"] or 0),
                             r.get("skip_reason", "") if o == "skipped" else r.get("error_signature", ""))
    return out


def classify(runs, expected=None, infra_re=INFRA_DEFAULT):
    """runs: list of {test: (outcome, dur, msg)} -> {test: row}"""
    expected = expected or len(runs)
    tests = sorted(set().union(*[set(r) for r in runs])) if runs else []
    rx = re.compile(infra_re, re.I)
    rows = {}
    for t in tests:
        got = [(i + 1, r[t]) for i, r in enumerate(runs) if t in r]
        outcomes = [g[1][0] for g in got]
        present = [g[0] for g in got]
        durs = [g[1][1] for g in got]
        msgs = [g[1][2] for g in got if g[1][0] in ("failed", "error")]
        skip_reasons = sorted({g[1][2] for g in got if g[1][0] == "skipped" and g[1][2]})
        s = set(outcomes)
        if len(present) < expected:
            cls = "incomplete_or_missing"
        elif s == {"passed"}:
            cls = "consistently_passing"
        elif s == {"skipped"}:
            cls = "consistently_skipped"
        elif s <= {"failed", "error"} and msgs and all(rx.search(m) for m in msgs):
            cls = "infrastructure_failure"
        elif s == {"failed"}:
            cls = "consistently_failing"
        elif s == {"error"}:
            cls = "consistently_erroring"
        elif s <= {"failed", "error"}:
            cls = "consistently_failing"
        else:
            cls = "infrastructure_failure" if msgs and all(rx.search(m) for m in msgs) else "unstable"
        mean = statistics.mean(durs) if durs else 0
        sd = statistics.stdev(durs) if len(durs) > 1 else 0
        rows[t] = {"test_id": t, "runs_expected": expected, "runs_present": len(present), "runs_present_indexes": ",".join(map(str, present)),
                   "outcomes_by_run": ",".join(f"r{i}:{o}" for i, o in zip(present, outcomes)), "classification": cls,
                   "skip_reason": " | ".join(skip_reasons)[:300], "duration_mean_s": round(mean, 4), "duration_stdev_s": round(sd, 4),
                   "duration_cv": round(sd / mean, 3) if mean > 0 else "N/A", "first_failure_message": (msgs[0][:200] if msgs else "")}
    return rows


FIELDS = ["test_id", "runs_expected", "runs_present", "runs_present_indexes", "outcomes_by_run", "classification", "skip_reason",
          "duration_mean_s", "duration_stdev_s", "duration_cv", "first_failure_message"]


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


def write_csv(path, rows, fields=None):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields or (list(rows[0].keys()) if rows else FIELDS))
        w.writeheader()
        w.writerows(rows)


def summarize(rows):
    return collections.Counter(r["classification"] for r in rows.values())


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("classify")
    c.add_argument("--runs", nargs="+", default=[], help="JUnit XML files, one per repeated run")
    c.add_argument("--records", nargs="+", default=[], help="M2 attempt_records.jsonl files, one per repeated run")
    c.add_argument("--out", required=True)
    c.add_argument("--label", default="runs")
    c.add_argument("--expected-runs", type=int, default=None)
    c.add_argument("--infra-regex", default=INFRA_DEFAULT)
    d = sub.add_parser("compare")
    d.add_argument("--a-runs", nargs="*", default=[], help="JUnit XML files (set A)")
    d.add_argument("--a-records", nargs="*", default=[], help="M2 attempt_records.jsonl files (set A)")
    d.add_argument("--b-runs", nargs="+", default=[], help="JUnit XML files (set B)")
    d.add_argument("--b-records", nargs="+", default=[], help="M2 attempt_records.jsonl files (set B)")
    d.add_argument("--out", required=True)
    d.add_argument("--a-label", default="A")
    d.add_argument("--b-label", default="B")
    d.add_argument("--infra-regex", default=INFRA_DEFAULT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    if a.cmd == "classify":
        runs = [read_run(p) for p in a.runs] + [read_records(p) for p in a.records]
        a.runs = list(a.runs) + list(a.records)
        if not runs:
            sys.exit("give --runs (JUnit XML) and/or --records (attempt_records.jsonl)")
        rows = classify(runs, a.expected_runs, a.infra_regex)
        write_csv(os.path.join(a.out, "per_test_repeated_runs.csv"), list(rows.values()))
        write_csv(os.path.join(a.out, "unstable_tests.csv"), [r for r in rows.values() if r["classification"] in ("unstable", "infrastructure_failure", "incomplete_or_missing")], FIELDS)
        sk = [{"test_id": r["test_id"], "classification": r["classification"], "skip_reason": r["skip_reason"], "skip_category": skip_category(r["skip_reason"]),
               "runs": r["runs_present"]} for r in rows.values() if r["skip_reason"]]
        write_csv(os.path.join(a.out, "skip_reason_classification.csv"), sk, ["test_id", "classification", "skip_reason", "skip_category", "runs"])
        cnt = summarize(rows)
        md = [f"# Repeated-run classification ({a.label})", "", f"- Generated {stamp} by unstable_tests.py {VERSION}",
              f"- Command: `python unstable_tests.py {' '.join(sys.argv[1:])}`", f"- Runs: {len(runs)} (" + ", ".join(os.path.basename(p) for p in a.runs) + ")",
              f"- Tests seen: **{len(rows)}**", "", "| class | tests |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in sorted(cnt.items())]
        sk = collections.Counter(r["skip_reason"] for r in rows.values() if r["classification"] == "consistently_skipped")
        if sk:
            md += ["", "Skip reasons (consistently skipped):", ""] + [f"- {n} x {r or '(no reason given)'}" for r, n in sk.most_common()]
        md += ["", f"Unstable tests: **{cnt.get('unstable', 0)}**; infrastructure failures: **{cnt.get('infrastructure_failure', 0)}**; incomplete or missing: **{cnt.get('incomplete_or_missing', 0)}**.",
               "A test missing from some runs is `incomplete_or_missing`; it is never counted as a pass."]
        open(os.path.join(a.out, "repeat_summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
        print("\n".join(md[:16]))
    else:
        a.a_runs = list(a.a_runs) + list(a.a_records)
        ra = classify([read_run(p) for p in a.a_runs[: len(a.a_runs) - len(a.a_records)]] + [read_records(p) for p in a.a_records], None, a.infra_regex)
        rb = classify([read_run(p) for p in a.b_runs] + [read_records(p) for p in a.b_records], None, a.infra_regex)
        a.b_runs = list(a.b_runs) + list(a.b_records)
        tests = sorted(set(ra) | set(rb))
        rows = []
        for t in tests:
            ca = ra[t]["classification"] if t in ra else "absent"
            cb = rb[t]["classification"] if t in rb else "absent"
            rows.append({"test_id": t, f"{a.a_label}_class": ca, f"{a.b_label}_class": cb, "same": "yes" if ca == cb else "NO",
                         f"{a.a_label}_skip_reason": ra[t]["skip_reason"] if t in ra else "", f"{a.b_label}_skip_reason": rb[t]["skip_reason"] if t in rb else ""})
        write_csv(os.path.join(a.out, "environment_comparison.csv"), rows)
        diff = [r for r in rows if r["same"] == "NO"]
        pairs = collections.Counter((r[f"{a.a_label}_class"], r[f"{a.b_label}_class"]) for r in diff)
        md = [f"# Environment comparison: {a.a_label} vs {a.b_label}", "", f"- Generated {stamp} by unstable_tests.py {VERSION}",
              f"- {a.a_label}: {len(a.a_runs)} runs, {len(ra)} tests; {a.b_label}: {len(a.b_runs)} runs, {len(rb)} tests",
              f"- Only in {a.a_label}: {sum(1 for r in rows if r[f'{a.b_label}_class'] == 'absent')}; only in {a.b_label}: {sum(1 for r in rows if r[f'{a.a_label}_class'] == 'absent')}",
              f"- Tests whose class differs: **{len(diff)}**", "", f"| {a.a_label} | {a.b_label} | tests |", "|---|---|---|"]
        md += [f"| {x} | {y} | {n} |" for (x, y), n in pairs.most_common()]
        md += ["", "Do not merge results from the two sets when the OS, Python version, optional-test phase or suite composition differ."]
        open(os.path.join(a.out, "environment_comparison.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
        print("\n".join(md[:14]))


if __name__ == "__main__":
    main()
