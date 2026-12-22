#!/usr/bin/env python3
"""Validate a selected-test list: one pytest node ID per line.
Usage: validate_test_list.py LIST [--inventory FILE]
Exit 0 = valid. Exit 78 = invalid (every problem is printed)."""
import argparse, hashlib, sys
from pathlib import Path

MAX_IDS, MAX_LEN = 5000, 500


def line_problems(line):
    if not line:
        return ["blank line"]
    p = []
    if line != line.strip():
        p.append("leading or trailing whitespace")
    if line[0] in "-@#":
        p.append("starts with '-', '@' or '#' (would be read as an option, argument file or comment)")
    if len(line) > MAX_LEN:
        p.append(f"longer than {MAX_LEN} characters")
    if any(ord(c) < 32 or ord(c) == 127 for c in line):
        p.append("control character")
    path, sep, name = line.partition("::")
    if not sep or not name:
        p.append("not a node ID (expected path.py::name)")
    else:
        parts = path.split("/")
        if not path.endswith(".py") or path.startswith("/") or "\\" in path or ".." in parts or "" in parts:
            p.append("unsafe or non-.py path")
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("list")
    ap.add_argument("--inventory")
    a = ap.parse_args()
    problems = []
    try:
        raw = Path(a.list).read_bytes()
    except OSError as e:
        print(f"INVALID: cannot read {a.list}: {e}")
        return 78
    if b"\x00" in raw:
        problems.append("NUL byte in file")
    if b"\r" in raw:
        problems.append("CR characters found (Windows line endings); fix with: sed -i 's/\\r$//' FILE")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        problems.append("not valid UTF-8")
        text = ""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()                      # one final newline is fine
    lines = [l.rstrip("\r") for l in lines]
    if not lines:
        problems.append("list is empty")
    if len(lines) > MAX_IDS:
        problems.append(f"more than {MAX_IDS} IDs")
    first = {}
    for i, line in enumerate(lines, 1):
        problems += [f"line {i}: {x}: {line[:80]!r}" for x in line_problems(line)]
        if line in first:
            problems.append(f"line {i}: duplicate of line {first[line]}: {line[:80]!r}")
        first.setdefault(line, i)
    if a.inventory:
        try:
            inv = {l.strip() for l in Path(a.inventory).read_text().splitlines() if "::" in l}
        except OSError as e:
            inv = set()
            problems.append(f"cannot read inventory {a.inventory}: {e}")
        if inv:
            unknown = [l for l in dict.fromkeys(lines) if l and l not in inv]
            if unknown:
                problems.append(f"{len(unknown)} ID(s) not in the inventory ({len(inv)} IDs), e.g.:")
                problems += [f"    {u[:120]}" for u in unknown[:10]]
    if problems:
        print(f"INVALID: {len(problems)} problem(s)")
        for p in problems[:30]:
            print("  -", p)
        return 78
    print(f"valid: {len(lines)} test IDs, sha256 {hashlib.sha256(raw).hexdigest()}")
    return 0


sys.exit(main())