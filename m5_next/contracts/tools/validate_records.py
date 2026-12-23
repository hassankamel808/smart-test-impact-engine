#!/usr/bin/env python3
"""Validate real attempt records against the contract and write a validation report.

  python validate_records.py --records <file-or-folder> [--records ...] [--schema ../attempt.v2.schema.json]
                             --out m2_schema_validation.md [--csv per_record.csv]

Checks: JSON Schema (every record), then collection rules (unique ids, intact retry chains, repeat groups).
A 'schema_version' field proves nothing by itself; this report lists what actually passed.
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stie_contract as sc  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", action="append", required=True)
    ap.add_argument("--schema", default=sc.SCHEMA_PATH)
    ap.add_argument("--out", required=True)
    ap.add_argument("--csv", default=None)
    a = ap.parse_args()
    schema = sc.load_schema(a.schema)
    val = sc.validator(schema)
    items, files = [], []
    for p in a.records:
        items += sc.load_records(p)
        files += [p] if os.path.isfile(p) else [os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs if f.endswith((".json", ".jsonl"))]
    rows, err_counter, valid_recs = [], collections.Counter(), []
    for src, rec in items:
        errs = sc.validate_record(rec, val) if isinstance(rec, dict) else ["(record): not a JSON object"]
        for e in errs:
            err_counter[e.split(": ", 1)[1][:110] if ": " in e else e] += 1
        rows.append({"source": src, "attempt_id": rec.get("attempt_id") if isinstance(rec, dict) else None,
                     "claimed_schema_version": rec.get("schema_version") if isinstance(rec, dict) else None,
                     "outcome": rec.get("outcome") if isinstance(rec, dict) else None,
                     "valid": "yes" if not errs else "no", "first_error": errs[0] if errs else ""})
        if not errs:
            valid_recs.append(rec)
    recs_only = [r for _, r in items if isinstance(r, dict)]
    is_v1 = str(schema.get("$id", "")).endswith("/1.0.0")
    findings = sc.check_collection_v1(recs_only) if is_v1 else sc.check_collection(recs_only)
    n, nv = len(rows), sum(1 for r in rows if r["valid"] == "yes")
    outc = collections.Counter(r["outcome"] for r in rows)
    claimed = collections.Counter(r["claimed_schema_version"] for r in rows)
    md = ["# Attempt-record validation report", "",
          f"- Generated: {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}",
          f"- Contract: `{os.path.basename(a.schema)}` ($id {schema.get('$id')}, sha256 {sha256(a.schema)[:16]}...)",
          "- Command: `python validate_records.py " + " ".join(sys.argv[1:]) + "`",
          "- Input files (sha256, first 16 characters):"]
    md += [f"  - `{f}` {sha256(f)[:16]}" for f in sorted(set(files))[:60]]
    md += ["", "## Result", "", f"- Records read: **{n}**; valid against the schema: **{nv}**; invalid: **{n - nv}**",
           f"- `schema_version` values claimed in the records: {dict(claimed)} (a claimed version is not evidence of compliance)",
           f"- Outcomes: {dict(outc)}"]
    if err_counter:
        md += ["", "## Most common schema errors", "", "| count | error |", "|---|---|"]
        md += [f"| {c} | {e.replace('|', '/')} |" for e, c in err_counter.most_common(15)]
    errs_c = [f for f in findings if f[0] == "error"]
    warn_c = [f for f in findings if f[0] == "warning"]
    md += ["", "## Collection checks (retry chains, repeat groups, duplicate ids)", "",
           f"- Errors: **{len(errs_c)}**; warnings: **{len(warn_c)}**"]
    md += [f"- ERROR `{c}`: {m}" for _, c, m in errs_c[:40]]
    md += [f"- warning `{c}`: {m}" for _, c, m in warn_c[:40]]
    if len(findings) > 80:
        md.append(f"- ... {len(findings) - 80} more findings are not listed")
    md += ["", "## Reading this report", "",
           "- An invalid record is not changed or dropped. If it cannot be represented, record the incompatibility and resolve the contract explicitly (new contract version or an x_ extension).",
           "- `repeat_missing` warnings mean an attempt is absent; absent attempts are never counted as passes."]
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["source"])
            w.writeheader()
            w.writerows(rows)
    start = next((i for i, l in enumerate(md) if l.startswith("## Result")), 0)
    print("\n".join(md[start:start + 14]))
    print(f"(full report: {a.out})")
    sys.exit(0 if nv == n and not errs_c else 1)


if __name__ == "__main__":
    main()
