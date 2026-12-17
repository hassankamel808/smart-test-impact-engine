#!/usr/bin/env python3
"""Unit cases for validate_test_list.py. Exit 0 if every case behaves as expected."""
import subprocess, sys, tempfile
from pathlib import Path

V = Path(__file__).resolve().parent / "validate_test_list.py"
INV = "tests/a.py::test_one\ntests/a.py::test_two[x y]\ntests/b.py::T::test_three\n"
OK = b"tests/a.py::test_one\ntests/b.py::T::test_three\n"
CASES = [  # name, content, use inventory, expected exit
    ("valid list", OK, False, 0),
    ("valid: no final newline, space in parameter id", b"tests/a.py::test_two[x y]", False, 0),
    ("empty file", b"", False, 78),
    ("blank line", b"tests/a.py::test_one\n\ntests/b.py::T::test_three\n", False, 78),
    ("duplicate id", OK + b"tests/a.py::test_one\n", False, 78),
    ("option-like line", b"--collect-only\n", False, 78),
    ("argument-file line", b"@/etc/passwd\n", False, 78),
    ("Windows line endings", OK.replace(b"\n", b"\r\n"), False, 78),
    ("absolute path", b"/etc/x.py::t\n", False, 78),
    ("path traversal", b"../x.py::t\n", False, 78),
    ("not a .py path", b"tests/a.txt::t\n", False, 78),
    ("no :: separator", b"tests/a.py\n", False, 78),
    ("control character", b"tests/a.py::t\tx\n", False, 78),
    ("NUL byte", b"tests/a.py::t\x00\n", False, 78),
    ("leading space", b" tests/a.py::test_one\n", False, 78),
    ("unknown id with inventory", b"tests/a.py::test_nope\n", True, 78),
    ("known ids with inventory", OK, True, 0),
]
failed = 0
with tempfile.TemporaryDirectory() as d:
    inv = Path(d) / "inv.txt"
    inv.write_text(INV)
    for name, content, use_inv, want in CASES:
        f = Path(d) / "list.txt"
        f.write_bytes(content)
        cmd = [sys.executable, str(V), str(f)] + (["--inventory", str(inv)] if use_inv else [])
        got = subprocess.run(cmd, capture_output=True, text=True).returncode
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: exit {got} (expected {want})")
print(f"{len(CASES) - failed} passed, {failed} failed")
sys.exit(1 if failed else 0)