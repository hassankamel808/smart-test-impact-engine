#!/usr/bin/env python3
"""Verify that an imported experiment is intact before it is run.
Usage: experiment_verify.py <experiment_dir> <tests_file> [--work-dir work]
Exit 0: ok, prints the manifest plus "prepared_dir" as one JSON object. Exit 83: any problem (stderr says which)."""
import argparse, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment_import as ei


def fail(msg):
    print(f"experiment verification failed: {msg}", file=sys.stderr)
    return 83


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment_dir")
    ap.add_argument("tests_file")
    ap.add_argument("--work-dir", default="work")
    a = ap.parse_args()
    exp = Path(a.experiment_dir)
    if exp.is_symlink() or not exp.is_dir():
        return fail(f"experiment folder not found, or a symlink: {exp}")
    exp = exp.absolute()
    mp = exp / "manifest.json"
    if mp.is_symlink() or not mp.is_file():
        return fail("manifest.json not found; run harness/import_experiment.sh first")
    try:
        man = json.loads(mp.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        return fail(f"manifest.json is unreadable: {e}")
    if not isinstance(man, dict) or man.get("manifest_version") != 1:
        return fail("unsupported manifest.json")
    if man.get("experiment_id") != exp.name:
        return fail("manifest experiment_id differs from the folder name")
    if man.get("base_commit") != ei.PIN:
        return fail("manifest base_commit is not the pinned commit")
    patch = exp / "changes.patch"
    if patch.is_symlink() or not patch.is_file() or ei.sha256_file(patch) != man.get("patch_sha256"):
        return fail("changes.patch is missing or does not match the manifest")
    tf = Path(a.tests_file)
    if tf.is_symlink() or not tf.is_file() or ei.sha256_file(tf) != man.get("test_list_sha256"):
        return fail("the test list is not the one that was imported (sha256 differs from the manifest)")
    prepared = Path(a.work_dir).absolute() / exp.name / "prepared"
    if prepared.is_symlink() or not prepared.is_dir():
        return fail(f"prepared source not found: {prepared} (run harness/import_experiment.sh)")
    for dp, dns, fns in os.walk(prepared):
        for n in dns + fns:
            if (Path(dp) / n).is_symlink():
                return fail(f"symlink inside the prepared source: {Path(dp, n)}")
    files = ei.read_dir(prepared)
    if len(files) != man.get("prepared_file_count") or ei.tree_hash(files) != man.get("prepared_tree_sha256"):
        return fail("the prepared source differs from the manifest; it was modified after the import")
    print(json.dumps(dict(man, prepared_dir=str(prepared))))
    return 0


sys.exit(main())