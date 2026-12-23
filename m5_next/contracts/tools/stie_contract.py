"""STIE attempt contract: schema loading, per-record validation and cross-record checks (v2.0.0).

Schema validation alone does not prove a record set is sound, so collection-level rules are checked here too:
unique attempt_id, intact retry chains (nothing overwritten), consistent repeat groups, and groups with
missing repeats (a missing attempt is reported; it is never treated as a pass).
"""
import collections
import json
import os

from jsonschema import Draft202012Validator

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(HERE, "..", "attempt.v2.schema.json")
CONTRACT_VERSION = "2.0.0"


def load_schema(path=SCHEMA_PATH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validator(schema=None):
    schema = schema or load_schema()
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_record(rec, val=None):
    """Return a list of 'path: message' strings (empty list = valid)."""
    val = val or validator()
    errs = []
    for e in sorted(val.iter_errors(rec), key=lambda e: [str(p) for p in e.absolute_path]):
        path = "/".join(str(p) for p in e.absolute_path) or "(record)"
        errs.append(f"{path}: {e.message[:220]}")
    return errs


def check_collection(records):
    """Cross-record findings: list of (severity, code, message). severity is 'error' or 'warning'."""
    out = []
    ids = collections.Counter(r.get("attempt_id") for r in records if r.get("attempt_id") is not None)
    for aid, n in ids.items():
        if n > 1:
            out.append(("error", "duplicate_attempt_id", f"attempt_id {aid} appears {n} times (a record was overwritten or copied)"))
    by_id = {r.get("attempt_id"): r for r in records}
    chains = collections.defaultdict(list)
    for r in records:
        try:
            key = (r["repeat"]["group_id"], r["repeat"]["index"], r["test_id"], r["strategy"]["name"])
        except (KeyError, TypeError):
            continue
        chains[key].append(r)
    for key, rs in chains.items():
        rs.sort(key=lambda r: r.get("attempt_number", 0))
        nums = [r.get("attempt_number") for r in rs]
        if nums != list(range(1, len(rs) + 1)):
            out.append(("error", "retry_chain_gap", f"{key}: attempt numbers {nums} are not 1..{len(rs)}"))
            continue
        for prev, cur in zip(rs, rs[1:]):
            if cur.get("previous_attempt_id") != prev.get("attempt_id"):
                out.append(("error", "retry_chain_broken",
                            f"{key}: attempt {cur['attempt_number']} points to {cur.get('previous_attempt_id')} instead of {prev.get('attempt_id')}"))
    for r in records:
        p = r.get("previous_attempt_id")
        if p and p not in by_id:
            out.append(("warning", "previous_attempt_missing", f"{r.get('attempt_id')} refers to {p}, which is not in this record set"))
    groups = collections.defaultdict(set)
    totals = collections.defaultdict(set)
    for r in records:
        try:
            g, i, t = r["repeat"]["group_id"], r["repeat"]["index"], r["test_id"]
            groups[(g, t)].add(i)
            totals[g].add(r["repeat"]["total"])
            if i > r["repeat"]["total"]:
                out.append(("error", "repeat_index_out_of_range", f"{r.get('attempt_id')}: index {i} > total {r['repeat']['total']}"))
        except (KeyError, TypeError):
            continue
    for g, ts in totals.items():
        if len(ts) > 1:
            out.append(("error", "repeat_total_inconsistent", f"group {g} declares different totals {sorted(ts)}"))
    for (g, t), idx in groups.items():
        tot = max(totals[g])
        missing = sorted(set(range(1, tot + 1)) - idx)
        if missing:
            out.append(("warning", "repeat_missing", f"group {g}, test {t}: repeat indexes {missing} of {tot} have no record (NOT counted as passes)"))
    return out


def load_records(path):
    """Read .json (object or list) or .jsonl files, or every such file in a directory. Returns [(source, record)]."""
    files = []
    if os.path.isdir(path):
        for root, _, fs in os.walk(path):
            files += [os.path.join(root, f) for f in sorted(fs) if f.endswith((".json", ".jsonl"))]
    else:
        files = [path]
    recs = []
    for f in files:
        with open(f, encoding="utf-8-sig") as fh:
            txt = fh.read()
        if f.endswith(".jsonl"):
            for n, ln in enumerate(txt.splitlines(), 1):
                if ln.strip():
                    recs.append((f"{f}:{n}", json.loads(ln)))
        else:
            data = json.loads(txt)
            for n, r in enumerate(data if isinstance(data, list) else [data]):
                recs.append((f"{f}[{n}]" if isinstance(data, list) else f, r))
    return recs


def check_collection_v1(records):
    """Cross-record checks for the M2 v1.0.0 record (no attempt_id: the key is run_id + test_id)."""
    out = []
    seen = collections.Counter((r.get("run_id"), r.get("test_id")) for r in records)
    for (run, tid), n in seen.items():
        if n > 1:
            out.append(("error", "duplicate_run_test", f"run {run}, test {tid}: {n} records (a record was overwritten or duplicated)"))
    idx = collections.defaultdict(set)
    for r in records:
        idx[r.get("run_id")].add(r.get("repeat_index"))
    for run, s_ in idx.items():
        if len(s_) > 1:
            out.append(("error", "repeat_index_inconsistent", f"run {run} has several repeat_index values {sorted(s_)}"))
    ids_by_run = collections.defaultdict(set)
    for r in records:
        ids_by_run[r.get("run_id")].add(r.get("test_id"))
    if ids_by_run:
        union = set().union(*ids_by_run.values())
        for run, ids in sorted(ids_by_run.items(), key=lambda kv: str(kv[0])):
            gone = union - ids
            if gone:
                out.append(("warning", "test_absent_from_run", f"run {run}: {len(gone)} tests present in other runs have no record here (NOT counted as passes)"))
    miss = [r for r in records if r.get("outcome") == "missing"]
    if miss:
        out.append(("warning", "missing_outcome_records", f"{len(miss)} records have outcome=missing (expected test absent from JUnit); never counted as passes"))
    for key in ("commit_sha", "image_id"):
        vals = {r.get(key) for r in records}
        if len(vals) > 1:
            out.append(("warning", f"mixed_{key}", f"records span {len(vals)} different {key} values: {sorted(map(str, vals))[:3]}"))
    return out
