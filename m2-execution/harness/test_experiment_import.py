#!/usr/bin/env python3
"""Tests for experiment_import.py (ZIP and bundle import, positive and negative paths).
Usage, from m2-execution/ in WSL or Linux:  BLACK_SRC=~/black python3 harness/test_experiment_import.py
Needs a Black clone that contains the pinned commit. That clone is only read: its .git directory is
compared before and after. Everything else lives in a temporary directory that is deleted at the end."""
import hashlib, io, json, os, shutil, subprocess, sys, tempfile, warnings, zipfile
from pathlib import Path

os.environ["GIT_OPTIONAL_LOCKS"] = "0"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment_import as ei

SRC = Path(os.environ.get("BLACK_SRC", "upstream/black")).expanduser().absolute()
PIN, MB = ei.PIN, 1 << 20
if not (SRC / ".git").exists():
    sys.exit(f"BLACK_SRC={SRC} is not a Black clone")


def listing(src):
    out = {}
    for root, _, names in os.walk(src / ".git"):
        for n in names:
            p = Path(root) / n
            st = p.stat()
            out[str(p.relative_to(src))] = (st.st_size, st.st_mtime_ns)
    return out


STATE_BEFORE, LIST_BEFORE = ei.src_state(SRC), listing(SRC)
T = Path(tempfile.mkdtemp(prefix="eitest."))
WORK = T / "work"
REPO = T / "repo"
PIN_FILES, PIN_EXECS, _ = ei.export_tree(SRC / ".git", PIN, 1)
GOOD_LIST = "tests/test_format.py::test_empty\ntests/test_black.py::BlackTestCase::test_is_filesystem_root\n"
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f": {detail}" if detail else ""), flush=True)


def change(files, path="src/black/__init__.py", suffix=b"\n# experiment change\n"):
    d = dict(files)
    d[path] = d[path] + suffix
    return d


def entry(name, data=b"x", mode=0o100644):
    zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    zi.create_system, zi.external_attr, zi.compress_type = 3, mode << 16, zipfile.ZIP_DEFLATED
    return zi, data


def write_zip(path, files, wrapper="", extra=()):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files.items():
                zi, _ = entry(wrapper + name, mode=0o100755 if PIN_EXECS.get(name) else 0o100644)
                z.writestr(zi, data)
            for zi, data in extra:
                z.writestr(zi, data)


def archive_zip(p):
    raw = subprocess.run(["git", "-C", str(SRC), "archive", "--format=zip", PIN], capture_output=True, check=True).stdout
    with zipfile.ZipFile(io.BytesIO(raw)) as zin, zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zout:
        for zi in zin.infolist():
            data = zin.read(zi)
            if zi.filename == "src/black/__init__.py":
                data += b"\n# experiment change\n"
            zout.writestr(zi, data)


def exp(eid, kind, fname, builder=None, test_list=GOOD_LIST, meta_edit=None, raw_meta=None):
    d = T / "exp" / eid
    d.mkdir(parents=True)
    meta = {"experiment_id": eid, "base_commit": PIN, "source": {"kind": kind, "file": fname},
            "test_list": "test_list.txt", "selection_method": "unit test", "author": "test"}
    if meta_edit:
        meta_edit(meta)
    (d / "metadata.json").write_text(raw_meta if raw_meta is not None else json.dumps(meta))
    (d / "test_list.txt").write_bytes(test_list.encode())
    if builder:
        builder(d / fname)
    return d


def run_imp(d, extra=()):
    p = subprocess.run([sys.executable, str(HERE / "experiment_import.py"), str(d), "--work-dir", str(WORK),
                        "--black-src", str(SRC), *extra], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def expect(name, d, want, extra=(), after=None):
    rc, out = run_imp(d, extra)
    ok, detail = rc == want, f"exit {rc} (expected {want})"
    if not ok:
        tail = [x for x in out.strip().splitlines() if x.strip()][-1:]
        detail += " | " + (tail[0][:220] if tail else "no output")
    elif after:
        ok, more = after(d)
        detail += " | " + more
    check(name, ok, detail)


def manifest(d):
    return json.loads((d / "manifest.json").read_text())


def after_ok(path="src/black/__init__.py", normalized=False):
    def f(d):
        man, prep = manifest(d), WORK / d.name / "prepared"
        patch = (d / "changes.patch").read_bytes()
        probs = []
        if man["changed_files"] != [{"status": "M", "path": path}]:
            probs.append(f"changed_files {man['changed_files']}")
        if (prep / ARCH).read_bytes() != PIN_FILES[ARCH]:
            probs.append("archival file not the pinned raw form")
        if normalized != (ARCH in " ".join(man["normalized"])):
            probs.append(f"normalized={man['normalized']}")
        if (prep / ".git").exists() or (prep / "src/_black_version.py").exists():
            probs.append(".git or _black_version.py in prepared")
        if hashlib.sha256(patch).hexdigest() != man["patch_sha256"] or not patch:
            probs.append("patch hash")
        if ei.tree_hash(ei.read_dir(prep)) != man["prepared_tree_sha256"]:
            probs.append("tree hash")
        return (not probs), ("; ".join(probs) or "manifest, patch and prepared tree agree")
    return f


ARCH = ei.ARCH

# ---------------- ZIP: positive ----------------
d_arch = exp("zip-git-archive", "zip", "m.zip", archive_zip)
expect("zip: git-archive ZIP (substituted .git_archival.txt) is normalized", d_arch, 0, after=after_ok(normalized=True))
before_manifest = (d_arch / "manifest.json").read_bytes()
expect("zip: importing the same inputs again is idempotent", d_arch, 0,
       after=lambda d: ((d / "manifest.json").read_bytes() == before_manifest, "committed manifest unchanged"))
expect("zip: raw files inside a wrapper folder", exp("zip-raw-wrapper", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), wrapper="black-modified/")), 0, after=after_ok())
junk_extra = [entry("src/black/__pycache__/x.pyc"), entry(".git/config"), entry("src/_black_version.py", b"version='x'")]
d = exp("zip-junk", "zip", "m.zip", lambda p: write_zip(p, change(PIN_FILES), extra=junk_extra))
expect("zip: junk and .git entries are skipped, not imported", d, 0, after=lambda d: (
    manifest(d)["zip"]["stripped_git_entries"] == 1 and "src/black/__pycache__/x.pyc" in manifest(d)["skipped_paths"],
    "listed in the manifest"))
# changed inputs for an existing experiment
write_zip(d_arch / "m.zip", change(PIN_FILES, suffix=b"\n# another change\n"))
expect("zip: changed inputs for an existing experiment are refused", d_arch, 83)

# ---------------- ZIP: negative ----------------
expect("zip: ../ traversal entry", exp("zip-traversal", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("../evil.py")])), 84)
expect("zip: absolute path entry", exp("zip-absolute", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("/etc/evil.py")])), 84)
expect("zip: backslash in a name", exp("zip-backslash", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("src\\evil.py")])), 84)
expect("zip: symlink entry", exp("zip-symlink", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("evil_link", b"/etc/passwd", 0o120777)])), 84)
expect("zip: duplicate entry names", exp("zip-duplicate", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("README.md", b"dup")])), 84)
expect("zip: names that differ only in case", exp("zip-case", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("readme.md", b"dup")])), 84)
expect("zip: compression bomb", exp("zip-bomb", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES), extra=[entry("tests/bomb.txt", b"\0" * (5 * MB))])), 84)
expect("zip: file over the per-file limit", exp("zip-bigfile", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES))), 84, extra=["--max-file-bytes", "1000"])
expect("zip: ZIP over the size limit", exp("zip-oversize", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES))), 84, extra=["--max-zip-bytes", "100"])
expect("zip: no pyproject.toml", exp("zip-nopyproject", "zip", "m.zip",
       lambda p: write_zip(p, {k: v for k, v in change(PIN_FILES).items() if k != "pyproject.toml"})), 84)
expect("zip: unexpected .git_archival.txt content", exp("zip-badarchival", "zip", "m.zip",
       lambda p: write_zip(p, change(change(PIN_FILES), ARCH, b"\nnode: nothing\n"))), 84)
expect("zip: corrupt ZIP", exp("zip-corrupt", "zip", "m.zip",
       lambda p: p.write_bytes(b"PK\x03\x04 this is not a zip")), 84)
expect("zip: not a ZIP at all", exp("zip-text", "zip", "m.zip", lambda p: p.write_text("hello")), 84)
expect("zip: pyproject.toml changed", exp("zip-pyproject", "zip", "m.zip",
       lambda p: write_zip(p, change(PIN_FILES, "pyproject.toml", b"\n# x\n"))), 82)
expect("zip: empty diff", exp("zip-empty", "zip", "m.zip", lambda p: write_zip(p, PIN_FILES)), 86)
many = dict(PIN_FILES)
for pth in [x for x in sorted(PIN_FILES) if x.endswith(".py")][:60]:
    many[pth] += b"\n# x\n"
expect("zip: more than 50 changed files", exp("zip-many", "zip", "m.zip", lambda p: write_zip(p, many)), 86)

# ---------------- metadata and list ----------------
ok_builder = lambda p: write_zip(p, change(PIN_FILES))
expect("meta: invalid JSON", exp("meta-badjson", "zip", "m.zip", ok_builder, raw_meta="{not json"), 83)
expect("meta: base_commit is not the pin", exp("meta-base", "zip", "m.zip", ok_builder,
       meta_edit=lambda m: m.update(base_commit="0" * 40)), 83)
expect("meta: source missing", exp("meta-nosource", "zip", "m.zip", ok_builder,
       meta_edit=lambda m: m.pop("source")), 83)
expect("meta: source file name with ../", exp("meta-trav", "zip", "m.zip", ok_builder,
       meta_edit=lambda m: m["source"].update(file="../x.zip")), 83)
expect("meta: source sha256 mismatch", exp("meta-sha", "zip", "m.zip", ok_builder,
       meta_edit=lambda m: m["source"].update(sha256="0" * 64)), 83)
expect("meta: experiment_id differs from the folder name", exp("meta-id", "zip", "m.zip", ok_builder,
       meta_edit=lambda m: m.update(experiment_id="other")), 83)
expect("meta: source file missing", exp("meta-nofile", "zip", "m.zip"), 83)
expect("list: option-like line is rejected (exit 78)", exp("list-bad", "zip", "m.zip", ok_builder,
       test_list="--collect-only\n"), 78)

# ---------------- bundle ----------------
subprocess.run(["git", "clone", "-q", "--no-hardlinks", "-c", "core.autocrlf=false", str(SRC), str(REPO)], check=True)


def G(*a, input=None):
    p = subprocess.run(["git", "-C", str(REPO), *a], input=input, capture_output=True, env=ENV)
    if p.returncode:
        raise RuntimeError(f"git {a}: {p.stderr.decode()[:200]}")
    return p.stdout.decode().strip()


def branch(name, base=PIN):
    G("checkout", "-q", "-B", name, base)


def commit_change(path="src/black/__init__.py", add=b"\n# experiment change\n"):
    f = REPO / path
    f.write_bytes(f.read_bytes() + add)
    G("commit", "-q", "-am", "experiment change")


def bundle(name, *args):
    out = T / f"{name}.bundle"
    G("bundle", "create", str(out), *args)
    return out


def copy_of(src):
    return lambda p: shutil.copyfile(src, p)


branch("exp1")
commit_change()
HEAD1 = G("rev-parse", "HEAD")
B1 = bundle("b1", f"{PIN}..exp1")


def after_bundle(d):
    man, prep = manifest(d), WORK / d.name / "prepared"
    names = set(G("ls-tree", "-r", "--name-only", HEAD1).splitlines())
    got = set(ei.read_dir(prep))
    probs = []
    if man["modified_commit"] != HEAD1 or man["bundle"]["commit_count"] != 1:
        probs.append("commit info")
    if man["changed_files"] != [{"status": "M", "path": "src/black/__init__.py"}]:
        probs.append("changed_files")
    if got != {n for n in names if not ei.is_junk(n)}:
        probs.append("file set differs from git ls-tree")
    return (not probs), ("; ".join(probs) or "commit, changes and file set agree with git")


d_b1 = exp("bundle-ok", "bundle", "m.bundle", copy_of(B1), meta_edit=lambda m: m.update(modified_commit=HEAD1))
expect("bundle: branch on the pin imports", d_b1, 0, after=after_bundle)
snap = (d_b1 / "manifest.json").read_bytes()
expect("bundle: importing the same inputs again is idempotent", d_b1, 0,
       after=lambda d: ((d / "manifest.json").read_bytes() == snap, "committed manifest unchanged"))

branch("exp_wrong", f"{PIN}~1")
commit_change()
expect("bundle: branch not based on the pin", exp("bundle-wrongbase", "bundle", "m.bundle",
       copy_of(bundle("bwrong", f"{PIN}~1..exp_wrong"))), 86)

branch("exp_sym")
G("update-index", "--add", "--cacheinfo", f"120000,{G('hash-object', '-w', '--stdin', input=b'target')},evil_link")
G("commit", "-q", "-m", "symlink")
expect("bundle: symlink in the tree", exp("bundle-symlink", "bundle", "m.bundle",
       copy_of(bundle("bsym", f"{PIN}..exp_sym"))), 85)

branch("exp_sub")
G("update-index", "--add", "--cacheinfo", f"160000,{PIN},subdir")
G("commit", "-q", "-m", "submodule")
expect("bundle: submodule entry in the tree", exp("bundle-submodule", "bundle", "m.bundle",
       copy_of(bundle("bsub", f"{PIN}..exp_sub"))), 85)

branch("exp_py")
commit_change("pyproject.toml", b"\n# x\n")
expect("bundle: pyproject.toml changed", exp("bundle-pyproject", "bundle", "m.bundle",
       copy_of(bundle("bpy", f"{PIN}..exp_py"))), 82)

branch("exp_empty")
G("commit", "-q", "--allow-empty", "-m", "empty")
expect("bundle: empty diff", exp("bundle-empty", "bundle", "m.bundle",
       copy_of(bundle("bempty", f"{PIN}..exp_empty"))), 86)

branch("exp_arch")
(REPO / ARCH).write_bytes(b"node: nothing\n")
G("commit", "-q", "-am", "archival")
expect("bundle: unexpected .git_archival.txt content", exp("bundle-arch", "bundle", "m.bundle",
       copy_of(bundle("barch", f"{PIN}..exp_arch"))), 85)

branch("exp_a")
commit_change()
branch("exp_b")
commit_change(add=b"\n# second\n")
B2 = bundle("btwo", f"^{PIN}", "exp_a", "exp_b")
expect("bundle: two branches and no bundle_ref", exp("bundle-two", "bundle", "m.bundle", copy_of(B2)), 85)
expect("bundle: two branches with bundle_ref", exp("bundle-two-ref", "bundle", "m.bundle", copy_of(B2),
       meta_edit=lambda m: m["source"].update(bundle_ref="exp_a")), 0)
expect("bundle: bundle_ref that does not exist", exp("bundle-noref", "bundle", "m.bundle", copy_of(B1),
       meta_edit=lambda m: m["source"].update(bundle_ref="nope")), 85)
expect("bundle: metadata modified_commit differs", exp("bundle-mc", "bundle", "m.bundle", copy_of(B1),
       meta_edit=lambda m: m.update(modified_commit="1" * 40)), 85)
expect("bundle: truncated file", exp("bundle-trunc", "bundle", "m.bundle",
       lambda p: p.write_bytes(B1.read_bytes()[: B1.stat().st_size // 2])), 85)
expect("bundle: not a bundle", exp("bundle-text", "bundle", "m.bundle", lambda p: p.write_text("hello")), 85)
expect("bundle: file over the size limit", exp("bundle-oversize", "bundle", "m.bundle", copy_of(B1)), 85,
       extra=["--max-bundle-bytes", "100"])

# ---------------- isolation ----------------
state_after, list_after = ei.src_state(SRC), listing(SRC)
check("reference clone: HEAD, status and refs unchanged", state_after == STATE_BEFORE)
check("reference clone: no file in .git added, removed or modified", list_after == LIST_BEFORE,
      "" if list_after == LIST_BEFORE else str(sorted(set(list_after.items()) ^ set(LIST_BEFORE.items()))[:3]))
cache = WORK / "black-cache.git"
check("cache: stays pristine (no origin remote, no experiment refs)",
      cache.exists()
      and "origin" not in subprocess.run(["git", "--git-dir", str(cache), "remote"], capture_output=True, text=True).stdout
      and not subprocess.run(["git", "--git-dir", str(cache), "for-each-ref", "refs/experiments"],
                             capture_output=True, text=True).stdout.strip())
shutil.rmtree(T, ignore_errors=True)
n_fail = RESULTS.count(False)
print(f"\n{len(RESULTS) - n_fail} passed, {n_fail} failed")
sys.exit(1 if n_fail else 0)