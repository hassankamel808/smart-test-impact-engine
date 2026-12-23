#!/usr/bin/env python3
"""Build the M5 evidence package (the versioned folder the leader asked for) from this pack, M2's repository and your own artifacts.

  python m5_next\\tools\\make_evidence.py --m2 C:\\Users\\iTECH\\stie-team --black-root . --out m5_submission_v1

Every step runs on its own: a failing step is written to evidence_run_log.txt and the build continues, so one missing input never hides the rest.
Raw input files are only read. Result files are written under --out (A_contract, B_canonical_stability, C_bugsinpy, D_missing_footprint, E_stage_d).
"""
import argparse
import csv
import datetime
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.dirname(HERE)
PY = sys.executable
LOG, MISSING = [], []
IGN = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")


def log(step, status, detail=""):
    LOG.append((step, status, detail))
    print(f"[{status:7}] {step} {detail}"[:200], flush=True)


def mk(p):
    os.makedirs(p, exist_ok=True)
    return p


def run(step, cmd, out_file=None, cwd=None, ok=(0,), expect=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        log(step, "FAILED", str(e))
        return False
    if out_file:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(f"$ {' '.join(cmd)}\n(exit code {p.returncode})\n\n{p.stdout}\n{p.stderr}")
    good = p.returncode in ok
    why = "" if good else f"exit {p.returncode}: {(p.stderr or p.stdout).strip()[-160:]}"
    if good and "Traceback (most recent call last)" in (p.stderr or ""):
        good, why = False, "the tool crashed: " + (p.stderr or "").strip()[-160:]
    if good and expect:
        gone = [e for e in expect if not os.path.exists(e)]
        if gone:
            good, why = False, "expected output not written: " + ", ".join(os.path.basename(g) for g in gone)
    log(step, "ok" if good else "FAILED", why)
    return good


def cp(src, dst, step=""):
    if not os.path.exists(src):
        MISSING.append(src)
        log(step or f"copy {os.path.basename(src)}", "MISSING", src)
        return False
    mk(os.path.dirname(dst))
    if os.path.isdir(src):
        shutil.copytree(src, dst, dirs_exist_ok=True, ignore=IGN)
    else:
        shutil.copy2(src, dst)
    return True


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m2", required=True, help="clone of the team repository (contains m2-execution/)")
    ap.add_argument("--black-root", default=".", help="the Black clone that contains artifacts/")
    ap.add_argument("--out", default="m5_submission_v1")
    ap.add_argument("--skip-tests", action="store_true", help="do not run the contract tests")
    ap.add_argument("--m4-handoff", default=None, help="folder with M4's stage-d-handoff files (fix_shas.csv, selected-tests-*.csv, ...)")
    ap.add_argument("--m4-mapping", default=None, help="M4's canonical-mapping-status.csv")
    a = ap.parse_args()
    print(f"Python: {sys.executable}")
    if sys.prefix == sys.base_prefix:
        print("WARNING: this is not a virtual environment. If your Black .venv has the packages, activate it first: .\\.venv\\Scripts\\Activate.ps1")
    try:
        import jsonschema  # noqa: F401
    except ImportError:
        sys.exit("STOP: the Python above has no 'jsonschema' package, so the validation steps cannot run.\n"
                 "Fix: activate the Black virtual environment (cd C:\\Users\\iTECH\\black ; .\\.venv\\Scripts\\Activate.ps1),\n"
                 "then:  python -m pip install jsonschema pytest   and run this command again.")
    try:
        import pytest  # noqa: F401
    except ImportError:
        print("WARNING: pytest is not installed in this Python, so the contract tests will be skipped (python -m pip install pytest).")
        a.skip_tests = True
        LOG.append(("contract tests", "MISSING", "pytest not installed"))
    root, out = os.path.abspath(a.black_root), os.path.abspath(a.out)
    art = os.path.join(root, "artifacts")
    m2art = os.path.join(os.path.abspath(a.m2), "m2-execution", "artifacts")
    if os.path.exists(out):
        shutil.rmtree(out)
    A, B, C, D, E = (mk(os.path.join(out, n)) for n in ("A_contract", "B_canonical_stability", "C_bugsinpy", "D_missing_footprint", "E_stage_d"))
    T, CT = os.path.join(PACK, "tools"), os.path.join(PACK, "contracts", "tools")
    S1, S2 = os.path.join(PACK, "contracts", "attempt.v1.schema.json"), os.path.join(PACK, "contracts", "attempt.v2.schema.json")
    rec = lambda i: os.path.join(m2art, f"run-00{i}", "attempt_records.jsonl")
    all9 = [rec(i) for i in range(1, 10)]
    have_m2 = all(os.path.exists(p) for p in all9)
    if not have_m2:
        log("M2 repository", "MISSING", f"expected nine attempt_records.jsonl under {m2art}")

    # ---------------- A: contract and M2 validation
    cp(os.path.join(PACK, "contracts"), os.path.join(A, "contracts"), "copy contracts")
    res = mk(os.path.join(A, "results"))
    if not a.skip_tests:
        run("contract tests", [PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", "--junitxml", os.path.join(res, "contract_tests_junit.xml")],
            os.path.join(res, "contract_tests_results.txt"), cwd=os.path.join(PACK, "contracts"))
    if have_m2:
        recs = [x for p in all9 for x in ("--records", p)]
        run("validate M2 records vs v1.0.0", [PY, os.path.join(CT, "validate_records.py"), "--schema", S1] + recs +
            ["--out", os.path.join(res, "m2_schema_validation.md"), "--csv", os.path.join(res, "m2_validation_rows.csv")], os.path.join(res, "m2_schema_validation_console.txt"),
            expect=[os.path.join(res, "m2_schema_validation.md")])
        run("contrast vs v2.0.0 (expected to fail)", [PY, os.path.join(CT, "validate_records.py"), "--schema", S2, "--records", rec(7),
                                                      "--out", os.path.join(res, "m2_vs_draft2_contrast.md")], os.path.join(res, "m2_vs_draft2_contrast_console.txt"), ok=(0, 1))
        ad = mk(os.path.join(res, "adapted"))
        for name, runs in (("restricted_007_009", (7, 8, 9)), ("unrestricted_001_006", (1, 2, 3, 4, 5, 6))):
            dest = os.path.join(ad, f"m2_{name}_as_v2.jsonl")
            if run(f"adapt {name}", [PY, os.path.join(PACK, "contracts", "adapters", "m2_v1_to_v2.py"), "--runs"] + [os.path.dirname(rec(i)) for i in runs] + ["--out", dest]):
                run(f"validate adapted {name}", [PY, os.path.join(CT, "validate_records.py"), "--schema", S2, "--records", dest,
                                                 "--out", os.path.join(res, f"m2_adapted_{name}_validation.md")], os.path.join(res, f"m2_adapted_{name}_console.txt"), ok=(0, 1),
                                                 expect=[os.path.join(res, f"m2_adapted_{name}_validation.md")])
        try:   # M2 asked for the SHA-256 of the original files to be recorded
            with open(os.path.join(res, "m2_original_files_sha256.txt"), "w", encoding="utf-8") as fo:
                for i in range(1, 10):
                    for n in ("attempt_records.jsonl", "meta.json", "junit.xml"):
                        pth = os.path.join(m2art, f"run-00{i}", n)
                        if os.path.exists(pth):
                            fo.write(f"{sha256(pth)}  run-00{i}/{n}\n")
            log("SHA-256 of M2 originals", "ok")
        except Exception as e:  # noqa: BLE001
            log("SHA-256 of M2 originals", "FAILED", str(e))
        # representative original + adapted records (run-007): first 3 passed and every skipped record
        try:
            sm = mk(os.path.join(A, "samples"))
            with open(rec(7), encoding="utf-8") as fh:
                orig = [json.loads(l) for l in fh if l.strip()]
            pick = [r for r in orig if r["outcome"] == "passed"][:3] + [r for r in orig if r["outcome"] != "passed"]
            ids = {r["test_id"] for r in pick}
            with open(os.path.join(sm, "original_run007_sample.jsonl"), "w", encoding="utf-8") as fo:
                fo.writelines(json.dumps(r) + "\n" for r in pick)
            with open(os.path.join(ad, "m2_restricted_007_009_as_v2.jsonl"), encoding="utf-8") as fh:
                adapted = [json.loads(l) for l in fh if l.strip()]
            with open(os.path.join(sm, "adapted_run007_sample.jsonl"), "w", encoding="utf-8") as fo:
                fo.writelines(json.dumps(r) + "\n" for r in adapted if r["x_m2_run_id"] == orig[0]["run_id"] and r["test_id"] in ids)
            log("samples", "ok", f"{len(pick)} original records")
        except Exception as e:  # noqa: BLE001
            log("samples", "FAILED", str(e))

    # ---------------- B: canonical stability
    if have_m2:
        U = os.path.join(T, "unstable_tests.py")
        for name, runs in (("canonical_all_9_runs", range(1, 10)), ("unrestricted_001_006", range(1, 7)), ("restricted_007_009", range(7, 10))):
            run(f"stability {name}", [PY, U, "classify", "--records"] + [rec(i) for i in runs] + ["--out", mk(os.path.join(B, name)), "--label", name],
                os.path.join(B, name + "_console.txt"))
        run("unrestricted vs restricted", [PY, U, "compare", "--a-records"] + [rec(i) for i in range(1, 7)] + ["--b-records"] + [rec(i) for i in range(7, 10)] +
            ["--out", mk(os.path.join(B, "unrestricted_vs_restricted")), "--a-label", "unrestricted_001_006", "--b-label", "restricted_007_009"])
        cp(os.path.join(B, "restricted_007_009", "unstable_tests.csv"), os.path.join(B, "unstable_tests_canonical.csv"))   # M2: reference runs are 007..009
        cp(os.path.join(B, "canonical_all_9_runs", "unstable_tests.csv"), os.path.join(B, "unstable_tests_all_nine_runs.csv"))
        cp(os.path.join(B, "canonical_all_9_runs", "per_test_repeated_runs.csv"), os.path.join(B, "per_test_comparison_nine_runs.csv"))
        cp(os.path.join(B, "canonical_all_9_runs", "skip_reason_classification.csv"), os.path.join(B, "skip_reason_classification.csv"))
        try:   # run groups come from each run's meta.json (the records themselves do not say whether a run was restricted)
            with open(os.path.join(B, "run_groups.csv"), "w", newline="", encoding="utf-8") as fo:
                w = csv.writer(fo)
                w.writerow(["folder", "meta_version", "execution_mode", "image_id", "commit"])
                for i in range(1, 10):
                    mp = os.path.join(m2art, f"run-00{i}", "meta.json")
                    with open(mp, encoding="utf-8") as fh:
                        m = json.load(fh)
                    w.writerow([f"run-00{i}", m.get("meta_version", ""), m.get("execution_mode", "(key absent)"), m.get("image_id", ""), m.get("commit_sha", m.get("commit", ""))])
            log("run groups from meta.json", "ok")
        except Exception as e:  # noqa: BLE001
            log("run groups from meta.json", "FAILED", str(e))
        xmls = [os.path.join(art, "timing", f"serial-{i}.xml") for i in (1, 2, 3)]
        if all(os.path.exists(x) for x in xmls):
            run("windows vs canonical", [PY, U, "compare", "--a-runs"] + xmls + ["--b-records"] + all9 + ["--out", mk(os.path.join(B, "windows_vs_canonical")),
                                                                                                      "--a-label", "windows", "--b-label", "canonical"])
        else:
            log("windows vs canonical", "MISSING", "artifacts/timing/serial-1..3.xml")
        coll, exp = os.path.join(art, "collected.txt"), os.path.join(m2art, "inventory", "expected_tests.txt")
        if os.path.exists(coll) and os.path.exists(exp):
            run("inventory comparison", [PY, os.path.join(T, "compare_inventories.py"), "--a", coll, "--b", exp, "--out", os.path.join(B, "inventory_comparison.md"),
                                         "--a-label", "windows", "--b-label", "m2"])
        else:
            log("inventory comparison", "MISSING", "artifacts/collected.txt or M2 expected_tests.txt")
        cp(os.path.join(m2art, "inventory", "expected_tests.txt"), os.path.join(B, "inputs", "m2_expected_tests.txt"))

    # ---------------- C: BugsInPy
    bp = os.path.join(art, "bugsinpy_pilot")
    if os.path.isdir(bp):
        run("BugsInPy correction", [PY, os.path.join(T, "bugsinpy_correct.py"), "--results", bp, "--out", mk(os.path.join(C, "corrected"))], os.path.join(C, "corrected_console.txt"))
        for f in glob.glob(os.path.join(bp, "attempt-*.json")):
            cp(f, os.path.join(C, "raw_attempts", os.path.basename(f)))
        cp(os.path.join(bp, "logs"), os.path.join(C, "logs"), "copy BugsInPy logs")
        for n in ("pilot_results.csv", "pilot_results.md"):
            cp(os.path.join(bp, n), os.path.join(C, "original_pilot_unmodified", n))
    else:
        log("BugsInPy", "MISSING", bp)
    cp(os.path.join(PACK, "docs", "bugsinpy_workaround.md"), os.path.join(C, "bugsinpy_workaround.md"))

    # ---------------- D: missing footprints
    mfd = os.path.join(art, "missing_footprint")
    mf_csv = os.path.join(mfd, "missing_footprint_tests.csv")
    if os.path.exists(mf_csv):
        run("missing-footprint policy", [PY, os.path.join(T, "missing_footprint_finalize.py"), "--csv", mf_csv, "--out", os.path.join(D, "missing_footprint_classification_final.csv")],
            os.path.join(D, "policy_console.txt"))
        for n in ("missing_footprint_report.md", "missing_footprint_tests.csv", "skip_run.log"):
            cp(os.path.join(mfd, n), os.path.join(D, "inputs", n))
        cp(os.path.join(art, "footprint_expanded.json"), os.path.join(D, "inputs", "footprint_expanded.json"))
        cp(os.path.join(art, "timing", "cov-expanded.log"), os.path.join(D, "inputs", "cov-expanded.log"))
        try:   # evidence excerpts for the classifications
            lines = ["EVIDENCE EXCERPTS (read-only extracts of the Black source at the pinned commit)", ""]
            bd = os.path.join(root, "src", "blackd", "__init__.py")
            lines.append("== blackd uses a process pool (src/blackd/__init__.py) ==")
            if os.path.exists(bd):
                with open(bd, encoding="utf-8") as fh:
                    for n, l in enumerate(fh, 1):
                        if any(k in l for k in ("Executor", "executor")):
                            lines.append(f"{n}: {l.rstrip()}")
            else:
                lines.append("(file not found)")
            for tf in ("tests/test_action.py", "tests/test_github_action.py"):
                p = os.path.join(root, *tf.split("/"))
                lines += ["", f"== first lines of {tf} (action tests) =="]
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as fh:
                        lines += [f"{n}: {l.rstrip()}" for n, l in zip(range(1, 31), fh)]
            with open(mf_csv, encoding="utf-8-sig") as fh:
                rows = list(csv.DictReader(fh))
            for code in ("R2", "R4"):
                lines += ["", f"== {code} tests =="] + [r["test_id"] for r in rows if r["reason"] == code]
            for tf in sorted({r["test_id"].split("::")[0] for r in rows if r["reason"] == "R2"}):
                p = os.path.join(root, *tf.split("/"))
                lines += ["", f"== lines mentioning subprocess / executor in {tf} =="]
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as fh:
                        lines += [f"{n}: {l.rstrip()}" for n, l in enumerate(fh, 1) if any(k in l for k in ("subprocess", "Executor", "executor", "ProcessPool"))]
            with open(os.path.join(D, "evidence_excerpts.txt"), "w", encoding="utf-8") as fo:
                fo.write("\n".join(lines) + "\n")
            log("evidence excerpts", "ok")
        except Exception as e:  # noqa: BLE001
            log("evidence excerpts", "FAILED", str(e))
    else:
        log("missing-footprint policy", "MISSING", mf_csv)
    for n in ("production_scope_recommendation.md", "missing_footprint_final.md"):
        cp(os.path.join(PACK, "docs", n), os.path.join(D, n))

    # ---------------- E: Stage D
    cases, coll = os.path.join(art, "cases"), os.path.join(art, "collected.txt")
    if os.path.isdir(cases) and os.path.exists(coll):
        run("Stage D reconciliation", [PY, os.path.join(T, "stage_d_reconcile.py"), "--cases", cases, "--collected", coll, "--out", mk(os.path.join(E, "reconciliation")), "--repo", root],
            os.path.join(E, "reconciliation_console.txt"))
        dg = mk(os.path.join(E, "diagnostic_42047e10"))
        for sel, target in (("coverage", 292), ("static", 328)):
            run(f"diagnostic 42047e10 {sel}", [PY, os.path.join(T, "stage_d_id_diagnostic.py"), "--cases", cases, "--case", "42047e10", "--selector", sel,
                                                  "--target", str(target), "--out-csv", os.path.join(dg, f"42047e10_{sel}_ids.csv")], os.path.join(dg, f"42047e10_{sel}_summary.txt"))
        for n in ("stage_d_reconcile.py", "stage_d_id_diagnostic.py"):
            cp(os.path.join(T, n), os.path.join(E, "scripts", n))
    else:
        log("Stage D", "MISSING", f"{cases} or {coll}")

    # ---------------- F: metrics, protocol, miss review, report skeleton
    F = mk(os.path.join(out, "F_metrics_protocol"))
    cp(os.path.join(PACK, "metrics"), os.path.join(F, "metrics"), "copy metrics")
    cp(os.path.join(PACK, "research"), os.path.join(out, "research"), "copy research skeleton")
    cp(os.path.join(PACK, "docs", "miss_review_guide.md"), os.path.join(F, "miss_review_guide.md"))
    if not a.skip_tests:
        run("metric tests", [PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"], os.path.join(F, "metric_tests_results.txt"), cwd=os.path.join(PACK, "metrics"))
    if os.path.isdir(cases):
        pin = mk(os.path.join(F, "pilot_stage_d_metrics"))
        pin_in = os.path.join(pin, "eval_input_stage_d_pilot.json")
        if run("Stage D pilot input", [PY, os.path.join(PACK, "metrics", "stage_d_to_eval_input.py"), "--cases", cases, "--out", pin_in], os.path.join(pin, "adapter_console.txt"), expect=[pin_in]):
            run("Stage D pilot metrics", [PY, os.path.join(PACK, "metrics", "stie_metrics.py"), "--input", pin_in, "--out", pin, "--pairs", "coverage:path", "static:coverage"],
                os.path.join(pin, "metrics_console.txt"), expect=[os.path.join(pin, "arm_summary.csv")])

    # ---------------- G: cross-check of M4's handoff
    if a.m4_handoff and a.m4_mapping:
        G = mk(os.path.join(out, "G_m4_crosscheck"))
        cmd = [PY, os.path.join(T, "check_m4_handoff.py"), "--handoff", a.m4_handoff, "--mapping", a.m4_mapping, "--inventory", os.path.join(m2art, "inventory", "expected_tests.txt"),
               "--out", os.path.join(G, "m4_handoff_check.md"), "--csv-dir", G]
        if os.path.isdir(cases):
            cmd += ["--stage-d-cases", cases]
        wm = os.path.join(art, "missing_footprint", "missing_footprint_tests.csv")
        if os.path.exists(wm):
            cmd += ["--windows-missing", wm]
        run("M4 handoff cross-check", cmd, os.path.join(G, "console.txt"), expect=[os.path.join(G, "m4_handoff_check.md")])
        cp(a.m4_handoff, os.path.join(G, "m4_inputs_as_received"), "copy M4 handoff")
        cp(a.m4_mapping, os.path.join(G, "m4_inputs_as_received", "canonical-mapping-status.csv"), "copy M4 mapping")
    else:
        log("M4 handoff cross-check", "skipped", "pass --m4-handoff and --m4-mapping to run it")

    # ---------------- labels for M4's shared inventory
    lab_dir = mk(os.path.join(out, "H_labels_for_m4"))
    lc = [PY, os.path.join(T, "export_labels.py"), "--cases", cases, "--out-dir", lab_dir, "--repo", root]
    if a.m4_mapping:
        lc += ["--inventory", a.m4_mapping]
    if a.m4_handoff and os.path.exists(os.path.join(a.m4_handoff, "fix_shas.csv")):
        lc += ["--fix-shas", os.path.join(a.m4_handoff, "fix_shas.csv")]
    bps = os.path.join(C, "corrected", "bugsinpy_trigger_status.csv")
    if os.path.exists(bps):
        lc += ["--bugsinpy-status", bps]
    if os.path.isdir(cases):
        run("labels export for M4", lc, os.path.join(lab_dir, "console.txt"), expect=[os.path.join(lab_dir, "m5_labels_pilot.csv")])
    cp(os.path.join(PACK, "docs", "m5_labels_for_m4.md"), os.path.join(lab_dir, "README.md"))

    # ---------------- docs, index, manifest
    for n in ("coordination_log.md", "progress_table.md", "messages_to_team.md"):
        cp(os.path.join(PACK, "docs", n), os.path.join(out, n))
    for n in ("make_evidence.py", "unstable_tests.py", "bugsinpy_correct.py", "missing_footprint_finalize.py", "compare_inventories.py"):
        cp(os.path.join(T, n), os.path.join(out, "scripts", n))
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with open(os.path.join(out, "evidence_run_log.txt"), "w", encoding="utf-8") as f:
        f.write(f"generated {now}\ncommand: {' '.join(sys.argv)}\n\n" + "\n".join(f"[{s}] {st} {d}" for st, s, d in [(x[1], x[0], x[2]) for x in LOG]) + "\n")
    idx = ["# M5 evidence package (checkpoint)", "", f"Generated {now}. Raw inputs were only read. See `progress_table.md` for status and `coordination_log.md` for open questions.", "",
           "| Leader's request | Where |", "|---|---|",
           "| A. Attempt contract, adapter, fixtures, contract tests and results | `A_contract/` (schemas in `contracts/`, results in `results/`, samples in `samples/`) |",
           "| B. Canonical stability: per-test comparison, unstable list, skip reasons, Windows vs canonical, inventory | `B_canonical_stability/` (nine runs; separate folders for unrestricted 001-006 and restricted 007-009) |",
           "| C. BugsInPy: corrected CSV, trigger-level status, attempt records, logs, workaround | `C_bugsinpy/` |",
           "| D. Missing footprints: final CSV, evidence, scope recommendation, 62 always-run list | `D_missing_footprint/` |",
           "| E. Stage D: reconciliation, selector detail, absent IDs, exact test IDs and outcomes, scripts, diagnostic for 42047e10 | `E_stage_d/` |",
           "| H. Labels M5 holds today, in long format, for M4's shared inventory | `H_labels_for_m4/` |",
           "| G. M4 handoff cross-check (inventory, counts, fallback set, blackd, Windows vs canonical footprint classes) | `G_m4_crosscheck/` |",
           "| F. Metric dictionary, calculator and tests, experiment protocol, miss taxonomy and review template, Stage D pilot metrics, final-report skeleton | `F_metrics_protocol/`, `research/` |", "",
           "`MANIFEST.csv` and `SHA256SUMS.txt` list every file. Steps that could not run are listed as MISSING or FAILED in `evidence_run_log.txt`."]
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(idx) + "\n")
    files = sorted(os.path.join(r, n) for r, _, fs in os.walk(out) for n in fs)
    with open(os.path.join(out, "MANIFEST.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "bytes", "sha256"])
        for p in files:
            w.writerow([os.path.relpath(p, out).replace("\\", "/"), os.path.getsize(p), sha256(p)])
    with open(os.path.join(out, "SHA256SUMS.txt"), "w", encoding="utf-8") as f:
        f.writelines(f"{sha256(p)}  {os.path.relpath(p, out).replace(chr(92), '/')}\n" for p in files)
    zp = out + ".zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(os.path.join(r, n) for r, _, fs in os.walk(out) for n in fs):
            z.write(p, os.path.join(os.path.basename(out), os.path.relpath(p, out)))
    bad = [s for s, st, _ in LOG if st in ("FAILED", "MISSING")]
    print(f"\n{len(files)} files -> {out}\nzip -> {zp}\nsteps needing attention: {len(bad)}" + ("".join(f"\n  - {b}" for b in bad)))


if __name__ == "__main__":
    main()
