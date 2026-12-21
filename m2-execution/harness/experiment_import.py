#!/usr/bin/env python3
"""Import one experiment (a ZIP or a Git bundle of a modified Black) into a prepared source tree.

Usage: experiment_import.py <experiment_dir> [--work-dir work] [--black-src PATH]
Host only (no Docker). The reference clone is never written to: a private bare cache
(<work-dir>/black-cache.git) is cloned from it once; everything else happens in that cache or
under <work-dir>/<experiment_id>/. Nothing from an archive is executed.
Writes <work-dir>/<id>/prepared/ (git-ignored) and, in the experiment folder, manifest.json and changes.patch.
Exit: 0 ok | 78 invalid test list | 80 validator or importer crashed | 82 pyproject.toml differs from the pin
      83 bad metadata, missing input, inputs changed since the committed manifest, cache problem
      84 ZIP rejected | 85 bundle rejected | 86 base mismatch, empty diff, too many changed files
      87 the reference clone changed during the import (should never happen)"""
import argparse, hashlib, json, os, re, shutil, stat, subprocess, sys, tempfile, threading, traceback, zipfile, zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

PIN = "0aa7ce6926f097d06e348edf89937d3f770b37f1"
HERE = Path(__file__).resolve().parent
E_LIST, E_CRASH, E_PYPROJECT, E_META, E_ZIP, E_BUNDLE, E_BASE, E_SRC = 78, 80, 82, 83, 84, 85, 86, 87
MB = 1 << 20
LIMITS = {"zip_bytes": 100 * MB, "bundle_bytes": 200 * MB, "expanded_bytes": 200 * MB, "file_bytes": 20 * MB,
          "files": 20000, "changed": 50, "ratio": 200}
ARCH = ".git_archival.txt"
SUBST = re.compile(rb"node: [0-9a-f]{40}\nnode-date: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)\n"
                   rb"describe-name:[ ]?[0-9A-Za-z._+-]{0,100}\n?")
JUNK_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".venv", "venv", ".idea", ".vscode"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_BADCH = re.compile(r"[\x00-\x1f\x7f\\]")


class Fail(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def git(*args, gitdir=None, C=None, cwd=None, input=None, env=None, ok=(0,)):
    cmd = ["git"]
    if gitdir is not None:
        cmd += ["--git-dir", str(gitdir)]
    if C is not None:
        cmd += ["-C", str(C)]
    cmd += list(args)
    e = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    if env:
        e.update(env)
    p = subprocess.run(cmd, input=input, capture_output=True, env=e, cwd=cwd)
    if p.returncode not in ok:
        raise RuntimeError(f"git {' '.join(map(str, args[:3]))} failed ({p.returncode}): "
                           f"{p.stderr.decode(errors='replace').strip()[:300]}")
    return p


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(MB), b""):
            h.update(b)
    return h.hexdigest()


def tree_hash(files):
    """Hash of paths and contents (not of permissions)."""
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(p.encode() + b"\0" + hashlib.sha256(files[p]).digest())
    return h.hexdigest()


def regular(p, code, what):
    if p.is_symlink() or not p.is_file():
        raise Fail(code, f"{what} missing or not a regular file: {p.name}")


def check_path(p, code):
    parts = p.split("/")
    if (not p or p.startswith("/") or _BADCH.search(p) or re.match(r"[A-Za-z]:", p) or len(p) > 240
            or any(x in ("", ".", "..") for x in parts)):
        raise Fail(code, f"unsafe path: {p!r}")


def is_junk(p):
    parts = p.split("/")
    if any(x in JUNK_DIRS or x.endswith(".egg-info") for x in parts[:-1]):
        return True
    return (parts[-1] in {".DS_Store", "Thumbs.db"} or p.endswith((".pyc", ".pyo"))
            or p == "src/_black_version.py" or parts[0] in {"build", "dist"})


def validate_tree(files, code):
    for need in ("pyproject.toml", "src/black/__init__.py"):
        if need not in files:
            raise Fail(code, f"missing {need}: not a Black source tree")
    if not any(p.startswith("tests/") for p in files):
        raise Fail(code, "missing tests/ directory")
    lows = Counter(p.lower() for p in files)
    clash = [p for p in files if lows[p.lower()] > 1]
    if clash:
        raise Fail(code, f"names that differ only in case: {clash[:3]}")
    ps = set(files)
    for p in files:
        parts = p.split("/")
        for i in range(1, len(parts)):
            if "/".join(parts[:i]) in ps:
                raise Fail(code, f"file and directory with the same name: {p!r}")


def normalize_archival(files, pin_files, code, notes):
    got = files.get(ARCH)
    if got is None or ARCH not in pin_files or got == pin_files[ARCH]:
        return
    data = got.replace(b"\r\n", b"\n")
    if data == pin_files[ARCH] or SUBST.fullmatch(data):
        files[ARCH] = pin_files[ARCH]
        notes.append(f"{ARCH} normalized to the pinned raw form")
        return
    raise Fail(code, f"unexpected content in {ARCH}: neither the pinned raw form nor a git-archive substituted form")


def read_blobs(gitdir, shas, code, limit=True):
    if not shas:
        return []
    p = subprocess.Popen(["git", "--git-dir", str(gitdir), "cat-file", "--batch"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def feed():
        try:
            p.stdin.write(("\n".join(shas) + "\n").encode())
        except BrokenPipeError:
            pass
        finally:
            try:
                p.stdin.close()
            except BrokenPipeError:
                pass

    t = threading.Thread(target=feed, daemon=True)
    t.start()
    out, total = [], 0
    try:
        for sha in shas:
            header = p.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise Fail(code, f"cannot read object {sha}")
            size = int(header[2])
            total += size
            if limit and (size > LIMITS["file_bytes"] or total > LIMITS["expanded_bytes"]):
                raise Fail(code, "a file or the tree is over the size limit")
            data = p.stdout.read(size)
            p.stdout.read(1)
            if len(data) != size:
                raise Fail(code, f"short read for object {sha}")
            out.append(data)
    finally:
        p.kill()
        p.wait()
        t.join(timeout=5)
    return out


def export_tree(gitdir, commit, code, limit=True):
    """Raw export of one commit's tree (git cat-file, no git-archive filters). Returns files, execs, skipped."""
    try:
        raw = git("ls-tree", "-r", "-z", "--full-tree", commit, gitdir=gitdir).stdout
    except RuntimeError as e:
        raise Fail(code, f"cannot read commit {commit}: {e}")
    entries = []
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        mode, typ, sha = meta.decode().split(" ")
        try:
            p = path.decode("utf-8")
        except UnicodeDecodeError:
            raise Fail(code, f"non-UTF-8 path: {path!r}")
        if typ != "blob" or mode not in ("100644", "100755"):
            raise Fail(code, f"unsupported entry (symlink or submodule?): mode {mode} at {p!r}")
        check_path(p, code)
        entries.append((p, mode == "100755", sha))
    if limit and len(entries) > LIMITS["files"]:
        raise Fail(code, "too many files in the tree")
    keep = [e for e in entries if not is_junk(e[0])]
    skipped = sorted(e[0] for e in entries if is_junk(e[0]))
    data = read_blobs(gitdir, [e[2] for e in keep], code, limit)
    files = {e[0]: d for e, d in zip(keep, data)}
    execs = {e[0]: e[1] for e in keep}
    return files, execs, skipped


def ensure_cache(work, black_src):
    cache = work / "black-cache.git"
    if not cache.exists():
        work.mkdir(parents=True, exist_ok=True)
        tmp = work / f"black-cache.git.tmp{os.getpid()}"
        try:
            git("clone", "-q", "-c", "transfer.fsckObjects=true", "--bare", "--no-local", str(black_src), str(tmp))
            git("remote", "remove", "origin", gitdir=tmp)
            git("cat-file", "-e", f"{PIN}^{{commit}}", gitdir=tmp)
            git("rev-list", "--objects", "--missing=error", PIN, gitdir=tmp)
        except RuntimeError as e:
            shutil.rmtree(tmp, ignore_errors=True)
            raise Fail(E_META, f"cannot build the cache from the reference clone ({black_src}): {e}")
        tmp.rename(cache)
    try:
        git("cat-file", "-e", f"{PIN}^{{commit}}", gitdir=cache)
    except RuntimeError:
        raise Fail(E_META, f"the cache {cache} does not contain the pinned commit")
    return cache


def src_state(src):
    try:
        return tuple(git(*a, C=src).stdout for a in (("rev-parse", "HEAD"), ("status", "--porcelain"), ("for-each-ref",)))
    except RuntimeError as e:
        raise Fail(E_META, f"reference clone not usable ({src}): {e}")


def read_zip(path):
    L = LIMITS
    files, execs, skipped, stripped = {}, {}, [], 0
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise Fail(E_ZIP, f"not a readable ZIP file: {e}")
    with zf:
        infos = zf.infolist()
        if len(infos) > L["files"]:
            raise Fail(E_ZIP, "too many entries")
        seen = Counter()
        for zi in infos:
            n = zi.filename
            if zi.flag_bits & 0x1:
                raise Fail(E_ZIP, f"encrypted entry: {n!r}")
            if zi.create_system == 3:
                m = (zi.external_attr >> 16) & 0xFFFF
                if m and not (stat.S_ISREG(m) or stat.S_ISDIR(m)):
                    raise Fail(E_ZIP, f"symlink or special file entry: {n!r}")
            core = n[:-1] if n.endswith("/") else n
            check_path(core, E_ZIP)
            seen[core] += 1
        dup = [n for n, c in seen.items() if c > 1]
        if dup:
            raise Fail(E_ZIP, f"duplicate entry names: {dup[:3]}")
        lows = Counter(n.lower() for n in seen)
        clash = [n for n in seen if lows[n.lower()] > 1]
        if clash:
            raise Fail(E_ZIP, f"entry names that differ only in case: {clash[:3]}")
        fis = [zi for zi in infos if not zi.filename.endswith("/") and zi.filename.split("/")[0] != "__MACOSX"]
        fnames = [zi.filename for zi in fis]
        if "pyproject.toml" in fnames:
            prefix = ""
        else:
            tops = {n.split("/")[0] for n in fnames if "/" in n}
            rootfiles = [n for n in fnames if "/" not in n]
            if len(tops) == 1 and not rootfiles and f"{next(iter(tops))}/pyproject.toml" in fnames:
                prefix = next(iter(tops)) + "/"
            else:
                raise Fail(E_ZIP, "pyproject.toml not found at the root or inside a single top-level folder")
        total = 0
        for zi in fis:
            rel = zi.filename[len(prefix):]
            parts = rel.split("/")
            if parts[0] == ".git":
                stripped += 1
                continue
            if ".git" in parts:
                raise Fail(E_ZIP, f"nested .git path: {rel!r}")
            if is_junk(rel):
                skipped.append(rel)
                continue
            if zi.file_size > L["file_bytes"]:
                raise Fail(E_ZIP, f"{rel!r} is over the per-file size limit")
            if zi.compress_size and zi.file_size > MB and zi.file_size / zi.compress_size > L["ratio"]:
                raise Fail(E_ZIP, f"{rel!r} has a suspicious compression ratio (ZIP bomb?)")
            total += zi.file_size
            if total > L["expanded_bytes"]:
                raise Fail(E_ZIP, "expanded size is over the limit")
            try:
                with zf.open(zi) as f:
                    data = f.read(zi.file_size + 1)
            except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError) as e:
                raise Fail(E_ZIP, f"cannot read {rel!r}: {e}")
            if len(data) != zi.file_size:
                raise Fail(E_ZIP, f"{rel!r}: size does not match the ZIP header")
            files[rel] = data
            if zi.create_system == 3:
                execs[rel] = bool((zi.external_attr >> 16) & 0o111)
    return files, execs, sorted(skipped), {"wrapper_folder": prefix.strip("/") or None,
                                           "stripped_git_entries": stripped, "entries": len(infos)}


def read_bundle(path, meta, repo, exp_id):
    try:
        git("bundle", "verify", str(path), gitdir=repo)
    except RuntimeError as e:
        raise Fail(E_BASE if "prerequisite" in str(e) else E_BUNDLE, f"git bundle verify failed: {e}")
    try:
        listing = git("bundle", "list-heads", str(path), gitdir=repo).stdout.decode().splitlines()
    except RuntimeError as e:
        raise Fail(E_BUNDLE, f"cannot list the bundle: {e}")
    refs = {}
    for ln in listing:
        sha, _, ref = ln.strip().partition(" ")
        if ref.startswith("refs/heads/"):
            refs[ref[len("refs/heads/"):]] = sha
    want = meta["source"].get("bundle_ref")
    if want:
        if want not in refs:
            raise Fail(E_BUNDLE, f"bundle_ref {want!r} is not a branch in the bundle (found {sorted(refs)})")
        name = want
    elif len(refs) == 1:
        name = next(iter(refs))
    else:
        raise Fail(E_BUNDLE, f"expected exactly one branch in the bundle, found {sorted(refs)}; set source.bundle_ref")
    ref = f"refs/experiments/{exp_id}/head"
    try:
        git("-c", "transfer.fsckObjects=true", "bundle", "unbundle", str(path), gitdir=repo)
        git("update-ref", ref, refs[name], gitdir=repo)
        head = git("rev-parse", "--verify", f"{ref}^{{commit}}", gitdir=repo).stdout.decode().strip()
        git("rev-list", "--objects", "--missing=error", head, gitdir=repo)
    except RuntimeError as e:
        raise Fail(E_BUNDLE, f"cannot import the bundle: {e}")
    mc = meta.get("modified_commit")
    if mc and mc != head:
        raise Fail(E_BUNDLE, f"metadata modified_commit {mc} differs from the bundle's {name} ({head})")
    if git("merge-base", "--is-ancestor", PIN, head, gitdir=repo, ok=(0, 1)).returncode != 0:
        raise Fail(E_BASE, "the pinned commit is not an ancestor of the modified commit")
    count = int(git("rev-list", "--count", f"{PIN}..{head}", gitdir=repo).stdout.decode().strip())
    log = git("log", "--format=%H%x09%s", "--max-count=50", f"{PIN}..{head}", gitdir=repo).stdout.decode(errors="replace")
    files, execs, skipped = export_tree(repo, head, E_BUNDLE)
    commits = [dict(zip(("sha", "subject"), ln.split("\t", 1))) for ln in log.splitlines() if "\t" in ln]
    return files, execs, skipped, {"modified_commit": head, "bundle_ref": name, "commit_count": count,
                                   "commits": commits, "verified": "git bundle verify + unbundle (full pack read) with fsckObjects"}

def write_tree(root, files, execs):
    root.mkdir(parents=True)
    for p in sorted(files):
        dest = root / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "xb") as f:
            f.write(files[p])
        os.chmod(dest, 0o755 if execs.get(p) else 0o644)


def read_dir(root):
    out = {}
    for dp, _, names in os.walk(root):
        for n in names:
            fp = Path(dp) / n
            out[fp.relative_to(root).as_posix()] = fp.read_bytes()
    return out


def make_tree(tmp, root, files, execs, label):
    gd = tmp / ".git"
    paths = sorted(files)
    shas = git("hash-object", "-w", "--no-filters", "--stdin-paths", gitdir=gd, cwd=root,
               input=("\n".join(paths) + "\n").encode()).stdout.decode().split()
    if len(shas) != len(paths):
        raise RuntimeError("hash-object output does not match the file list")
    idx = str(tmp / f"index.{label}")
    lines = "".join(f"{'100755' if execs.get(p) else '100644'} {s}\t{p}\n" for p, s in zip(paths, shas))
    git("update-index", "--add", "--index-info", gitdir=gd, cwd=tmp, input=lines.encode(), env={"GIT_INDEX_FILE": idx})
    return git("write-tree", gitdir=gd, cwd=tmp, env={"GIT_INDEX_FILE": idx}).stdout.decode().strip()


def make_patch(tmp, pin_dir, pin_files, pin_execs, prep_dir, files, execs):
    git("init", "-q", str(tmp))
    a = make_tree(tmp, pin_dir, pin_files, pin_execs, "a")
    b = make_tree(tmp, prep_dir, files, execs, "b")
    base = ["diff-tree", "-r", "--no-renames", "--no-color", "--no-ext-diff"]
    patch = git(*base, "-p", "--binary", "--full-index", "--no-textconv", a, b, gitdir=tmp / ".git").stdout
    num = git(*base, "--numstat", a, b, gitdir=tmp / ".git").stdout.decode()
    add = dele = 0
    for ln in num.splitlines():
        x, y, _ = ln.split("\t", 2)
        add += int(x) if x != "-" else 0
        dele += int(y) if y != "-" else 0
    return patch, add, dele


def roundtrip(pin_files, pin_execs, patch, files):
    rt = Path(tempfile.mkdtemp(prefix="ei-rt."))
    try:
        write_tree(rt / "t", pin_files, pin_execs)
        (rt / "changes.patch").write_bytes(patch)
        git("-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "apply", "-p1", "--whitespace=nowarn",
            str(rt / "changes.patch"), cwd=rt / "t")
        if tree_hash(read_dir(rt / "t")) != tree_hash(files):
            raise Fail(E_BASE, "round-trip check failed: the pinned tree plus changes.patch is not the prepared tree")
    except RuntimeError as e:
        raise Fail(E_BASE, f"round-trip check failed: {e}")
    finally:
        shutil.rmtree(rt, ignore_errors=True)


def diff_sets(pin_files, pin_execs, files, execs):
    out = []
    for p in sorted(set(pin_files) | set(files)):
        a, b = pin_files.get(p), files.get(p)
        if a is None:
            out.append(("A", p))
        elif b is None:
            out.append(("D", p))
        elif a != b:
            out.append(("M", p))
        elif pin_execs.get(p) != execs.get(p):
            out.append(("T", p))
    return out


def plain(s):
    return isinstance(s, str) and NAME.fullmatch(s) is not None and ".." not in s


def load_meta(expdir):
    mp = expdir / "metadata.json"
    regular(mp, E_META, "metadata.json")
    if mp.stat().st_size > 65536:
        raise Fail(E_META, "metadata.json is too large")
    try:
        m = json.loads(mp.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise Fail(E_META, f"metadata.json is not valid JSON: {e}")
    if not isinstance(m, dict):
        raise Fail(E_META, "metadata.json must contain a JSON object")
    if not plain(m.get("experiment_id")) or m["experiment_id"] != expdir.name:
        raise Fail(E_META, "experiment_id must be a plain name equal to the experiment folder name")
    if m.get("base_commit") != PIN:
        raise Fail(E_META, f"base_commit must be the pinned commit {PIN}")
    s = m.get("source")
    if not isinstance(s, dict) or s.get("kind") not in ("zip", "bundle") or not plain(s.get("file")):
        raise Fail(E_META, "source must be {kind: zip|bundle, file: <plain file name>}")
    if not plain(m.get("test_list")):
        raise Fail(E_META, "test_list must be a plain file name in the experiment folder")
    for k in ("selection_method", "author"):
        if k in m and not isinstance(m[k], str):
            raise Fail(E_META, f"{k} must be a string")
    if s.get("sha256") is not None and not re.fullmatch(r"[0-9a-f]{64}", str(s["sha256"])):
        raise Fail(E_META, "source.sha256 must be 64 lowercase hex characters")
    if m.get("modified_commit") is not None and not re.fullmatch(r"[0-9a-f]{40}", str(m["modified_commit"])):
        raise Fail(E_META, "modified_commit must be 40 lowercase hex characters")
    br = s.get("bundle_ref")
    if br is not None and not (isinstance(br, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", br) and ".." not in br):
        raise Fail(E_META, "source.bundle_ref is not a plain branch name")
    return m


STABLE = ("experiment_id", "base_commit", "modified_commit", "source_kind", "source_file", "source_sha256",
          "test_list_sha256", "patch_sha256", "prepared_tree_sha256")


def run(a):
    for k in LIMITS:
        v = getattr(a, "max_" + k)
        if v is not None:
            LIMITS[k] = v
    expdir = Path(a.experiment_dir)
    if expdir.is_symlink() or not expdir.is_dir():
        raise Fail(E_META, f"experiment folder not found (or a symlink): {expdir}")
    expdir = expdir.absolute()
    meta = load_meta(expdir)
    exp_id, kind, fname = meta["experiment_id"], meta["source"]["kind"], meta["source"]["file"]
    src_file = expdir / fname
    regular(src_file, E_META, "source file")
    size = src_file.stat().st_size
    cap, code = (LIMITS["zip_bytes"], E_ZIP) if kind == "zip" else (LIMITS["bundle_bytes"], E_BUNDLE)
    if size > cap:
        raise Fail(code, f"{fname} is {size} bytes, over the {cap} byte limit")
    src_sha = sha256_file(src_file)
    if meta["source"].get("sha256") and meta["source"]["sha256"] != src_sha:
        raise Fail(E_META, "the source file's sha256 does not match metadata.json")
    tl = expdir / meta["test_list"]
    regular(tl, E_META, "test list")
    if tl.stat().st_size > MB:
        raise Fail(E_META, "test list is too large")
    v = subprocess.run([sys.executable, str(HERE / "validate_test_list.py"), str(tl)], capture_output=True, text=True)
    if v.returncode == 78:
        raise Fail(E_LIST, "invalid test list:\n" + v.stdout.strip())
    if v.returncode != 0:
        raise Fail(E_CRASH, f"the list validator failed to run: {v.stderr.strip()[-300:]}")
    tl_sha, tl_count = sha256_file(tl), len(tl.read_text(encoding="utf-8").splitlines())

    work, black_src = Path(a.work_dir).absolute(), Path(a.black_src).absolute()
    existing = expdir / "manifest.json"
    wexp = work / exp_id
    if (wexp / "prepared").exists() and not existing.exists():
        raise Fail(E_META, f"{wexp / 'prepared'} exists but the experiment has no committed manifest.json; refusing to overwrite it")
    new, pin_dir, tmp, repo = wexp / "prepared.new", wexp / "pin_export", wexp / "tmp_repo", wexp / "repo.git"
    before = src_state(black_src)
    try:
        cache = ensure_cache(work, black_src)
        wexp.mkdir(parents=True, exist_ok=True)
        for d in (new, pin_dir, tmp, repo):
            shutil.rmtree(d, ignore_errors=True)
        pin_files, pin_execs, _ = export_tree(cache, PIN, E_META, limit=False)
        notes = []
        if kind == "zip":
            files, zexecs, skipped, info = read_zip(src_file)
            execs = {p: (pin_execs[p] if p in pin_execs else zexecs.get(p, False)) for p in files}
            code, modified = E_ZIP, None
            verification = "content diff against the pinned tree (a ZIP has no history)"
        else:
            git("clone", "-q", "--bare", "--no-hardlinks", str(cache), str(repo))
            git("remote", "remove", "origin", gitdir=repo)
            files, execs, skipped, info = read_bundle(src_file, meta, repo, exp_id)
            code, modified = E_BUNDLE, info["modified_commit"]
            verification = "the pinned commit is an ancestor of the modified commit"
        normalize_archival(files, pin_files, code, notes)
        if notes and ARCH in files:
            execs[ARCH] = pin_execs.get(ARCH, False)
        validate_tree(files, code)
        if files["pyproject.toml"] != pin_files["pyproject.toml"]:
            hint = (" (identical after removing CR characters: line endings?)"
                    if files["pyproject.toml"].replace(b"\r\n", b"\n") == pin_files["pyproject.toml"] else "")
            raise Fail(E_PYPROJECT, "pyproject.toml differs from the pinned revision; the image holds the "
                                    "dependencies locked for it" + hint)
        changed = diff_sets(pin_files, pin_execs, files, execs)
        if not changed:
            raise Fail(E_BASE, "the modified source is identical to the pinned tree (empty diff)")
        if kind == "zip" and len(changed) > LIMITS["changed"]:
            crlf = sum(1 for s, p in changed if s == "M" and b"\r\n" in files[p] and b"\r\n" not in pin_files[p])
            raise Fail(E_BASE, f"{len(changed)} files differ from the pin (limit {LIMITS['changed']}); {crlf} of them gained "
                               "CRLF line endings. Wrong base, or a Windows checkout with autocrlf?")
        write_tree(new, files, execs)
        write_tree(pin_dir, pin_files, pin_execs)
        patch, added, deleted = make_patch(tmp, pin_dir, pin_files, pin_execs, new, files, execs)
        if not patch:
            raise Fail(E_BASE, "empty patch")
        roundtrip(pin_files, pin_execs, patch, files)
        manifest = {
            "manifest_version": 1, "experiment_id": exp_id,
            "imported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "base_commit": PIN, "modified_commit": modified, "base_verification": verification,
            "source_kind": kind, "source_file": fname, "source_sha256": src_sha, "source_size": size,
            "test_list": meta["test_list"], "test_list_sha256": tl_sha, "test_list_count": tl_count,
            "selection_method": meta.get("selection_method"), "author": meta.get("author"),
            "changed_files": [{"status": s, "path": p} for s, p in changed],
            "lines_added": added, "lines_deleted": deleted,
            "patch_sha256": hashlib.sha256(patch).hexdigest(), "patch_bytes": len(patch),
            "prepared_tree_sha256": tree_hash(files), "prepared_file_count": len(files),
            "normalized": notes, "skipped_paths": skipped,
            kind: info,
            "tooling": {"python": sys.version.split()[0], "git": git("--version").stdout.decode().strip(),
                        "importer_sha256": sha256_file(Path(__file__))},
        }
        patch_path = expdir / "changes.patch"
        if existing.exists():
            try:
                old = json.loads(existing.read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError) as e:
                raise Fail(E_META, f"committed manifest.json is unreadable: {e}")
            diff = [k for k in STABLE if old.get(k) != manifest[k]]
            if diff:
                raise Fail(E_META, f"inputs or results differ from the committed manifest.json: {diff}. "
                                   "Use a new experiment id for changed inputs.")
            if patch_path.exists() and sha256_file(patch_path) != manifest["patch_sha256"]:
                raise Fail(E_META, "committed changes.patch does not match the regenerated patch")
        prepared = wexp / "prepared"
        if prepared.exists():
            shutil.rmtree(prepared)
        new.rename(prepared)
        if not patch_path.exists():
            patch_path.write_bytes(patch)
        if not existing.exists():
            with open(existing, "w", encoding="utf-8", newline="\n") as f:
                json.dump(manifest, f, indent=1, sort_keys=True)
                f.write("\n")
        print(f"imported {exp_id} ({kind}): {len(changed)} changed file(s), +{added} -{deleted}")
        print(f"  source sha256   {src_sha}")
        print(f"  prepared tree   {manifest['prepared_tree_sha256']} -> {prepared}")
        print(f"  patch sha256    {manifest['patch_sha256']} -> {patch_path}")
    except RuntimeError as e:
        raise Fail(E_CRASH, f"internal git error: {e}")
    finally:
        for d in (new, pin_dir, tmp, repo):
            shutil.rmtree(d, ignore_errors=True)
        if src_state(black_src) != before:
            raise Fail(E_SRC, "the reference clone changed during the import")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("experiment_dir")
    ap.add_argument("--work-dir", default="work")
    ap.add_argument("--black-src", default=os.environ.get("BLACK_SRC", "upstream/black"))
    for k in LIMITS:  # limit overrides exist for the tests
        ap.add_argument("--max-" + k.replace("_", "-"), type=int, dest="max_" + k, help=argparse.SUPPRESS)
    a = ap.parse_args()
    try:
        run(a)
    except Fail as e:
        print(f"import failed (exit {e.code}): {e}", file=sys.stderr)
        return e.code
    except Exception:
        traceback.print_exc()
        return E_CRASH
    return 0


if __name__ == "__main__":
    sys.exit(main())