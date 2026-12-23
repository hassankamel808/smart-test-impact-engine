#!/usr/bin/env python3
"""Field-level comparison of two JSON Schemas (e.g. the approved contract vs the schema M2 adopted).

  python compare_schemas.py --ours ../attempt.v2.schema.json --theirs m2_schema.json --out compatibility_diff.md

Reports fields only in one schema, type / enum / required / pattern differences, and likely renames.
Local $ref (#/$defs/..., #/definitions/...) and allOf property merging are resolved.
"""
import argparse
import difflib
import json


def resolve(node, root):
    seen = 0
    while isinstance(node, dict) and "$ref" in node and seen < 20:
        cur = root
        for p in node["$ref"].lstrip("#/").split("/"):
            cur = cur[p.replace("~1", "/").replace("~0", "~")]
        node, seen = cur, seen + 1
    return node


def flatten(node, root, path="", out=None):
    out = {} if out is None else out
    node = resolve(node, root)
    if not isinstance(node, dict):
        return out
    props = dict(node.get("properties", {}))
    req = set(node.get("required", []))
    for sub in node.get("allOf", []):
        sub = resolve(sub, root)
        props.update(sub.get("properties", {}))
        req |= set(sub.get("required", []))
    for key in ("oneOf", "anyOf"):
        for sub in node.get(key, []):
            sub = resolve(sub, root)
            if isinstance(sub, dict) and sub.get("properties"):
                props.update(sub["properties"])
    for name, sub in props.items():
        p = f"{path}.{name}" if path else name
        s = resolve(sub, root)
        t = s.get("type")
        enum = s.get("enum") or ([s["const"]] if "const" in s else None)
        out[p] = {"type": sorted(t) if isinstance(t, list) else ([t] if t else []),
                  "enum": sorted(map(str, enum)) if enum else None, "required": name in req, "pattern": s.get("pattern")}
        if s.get("type") == "array" and isinstance(s.get("items"), dict):
            flatten(s["items"], root, p + "[]", out)
        elif s.get("type") == "object" or "properties" in s or "allOf" in s:
            flatten(s, root, p, out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", required=True)
    ap.add_argument("--theirs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    A, B = (json.load(open(x, encoding="utf-8")) for x in (a.ours, a.theirs))
    fa, fb = flatten(A, A), flatten(B, B)
    only_a, only_b = sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))
    md = ["# Schema compatibility diff", "", f"- Ours: `{a.ours}` ({A.get('$id', 'no $id')})", f"- Theirs: `{a.theirs}` ({B.get('$id', 'no $id')})",
          f"- Fields: ours {len(fa)}, theirs {len(fb)}, shared {len(set(fa) & set(fb))}", ""]
    md += ["## Only in ours (missing from theirs)", ""] + ([f"- `{p}` (required: {fa[p]['required']})" for p in only_a] or ["- none"])
    md += ["", "## Only in theirs (added by them)", ""] + ([f"- `{p}` (required: {fb[p]['required']}, type {fb[p]['type']})" for p in only_b] or ["- none"])
    md += ["", "## Likely renames", ""]
    sugg = []
    for pa in only_a:
        leaf_a, parent_a = pa.rsplit(".", 1)[-1], pa.rsplit(".", 1)[0] if "." in pa else ""
        cands = [pb for pb in only_b if (pb.rsplit(".", 1)[0] if "." in pb else "") == parent_a]
        m = difflib.get_close_matches(leaf_a, [c.rsplit(".", 1)[-1] for c in cands], n=1, cutoff=0.55)
        if m:
            sugg.append(f"- `{pa}` -> `{(parent_a + '.' if parent_a else '') + m[0]}`")
    md += sugg or ["- none detected"]
    md += ["", "## Differences on shared fields", "", "| field | what differs | ours | theirs |", "|---|---|---|---|"]
    n = 0
    for p in sorted(set(fa) & set(fb)):
        for k in ("type", "required", "pattern"):
            if fa[p][k] != fb[p][k]:
                md.append(f"| `{p}` | {k} | {fa[p][k]} | {fb[p][k]} |"); n += 1
        ea, eb = set(fa[p]["enum"] or []), set(fb[p]["enum"] or [])
        if ea != eb and (ea or eb):
            md.append(f"| `{p}` | enum | -{sorted(ea - eb)} | +{sorted(eb - ea)} |"); n += 1
    if not n:
        md.append("| - | no differences on shared fields | | |")
    md += ["", "Conditional rules (if/then), value formats and cross-record rules are not compared here; run both schemas against the same records with validate_records.py."]
    open(a.out, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:30]))


if __name__ == "__main__":
    main()
