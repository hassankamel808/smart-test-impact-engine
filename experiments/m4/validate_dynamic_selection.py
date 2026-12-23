"""Validate dynamic-selection outputs: schema, cross-field rules, provenance and trace.

Usage: python validate_dynamic_selection.py [DIRECTORY]   (default: dynamic-selection)

Checks per <fix>.json:
- JSON Schema (Draft 2020-12) in dynamic-selection.schema.json, and
  dynamic-selection-provenance.schema.json for <fix>.provenance.json
- selected_tests_count == len(selected_tests); changed_files_count == len(changed_files)
- unique test_id; test_file and test_name derived from test_id
- base/head commits and status agree with <fix>.provenance.json
- every selected ID is in the selection inventory, whose SHA-256 matches the provenance
- total_tests equals the selection inventory size
- <fix>.trace.json lists exactly the selected tests, each with the same reason and evidence
Exit status 0 when every file passes, 1 otherwise.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent


def inventory_ids(block):
    path = REPO / block["path"]
    if path.is_dir():
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        path = path / manifest["artifacts"]["test_inventory"]["path"]
    return {line for line in path.read_text(encoding="utf-8-sig").splitlines() if line}


def digest(ids):
    return hashlib.sha256(("\n".join(sorted(ids)) + "\n").encode("utf-8")).hexdigest()


def check(result_path, validator, provenance_validator=None):
    errors = []
    result = json.loads(result_path.read_text(encoding="utf-8"))
    errors += [f"schema: {e.message}" for e in validator.iter_errors(result)]
    tests = result.get("selected_tests", [])
    ids = [t["test_id"] for t in tests]
    if result.get("selected_tests_count") != len(tests):
        errors.append("selected_tests_count differs from the array length")
    if result.get("changed_files_count") != len(result.get("changed_files", [])):
        errors.append("changed_files_count differs from the array length")
    if len(ids) != len(set(ids)):
        errors.append("duplicate test_id")
    for test in tests:
        test_file, _, rest = test["test_id"].partition("::")
        if test["test_file"] != test_file or test["test_name"] != rest.rsplit("::", 1)[-1]:
            errors.append(f"test_file/test_name not derived from {test['test_id']}")

    provenance_path = result_path.with_name(result_path.stem + ".provenance.json")
    trace_path = result_path.with_name(result_path.stem + ".trace.json")
    if not provenance_path.exists() or not trace_path.exists():
        return errors + ["missing provenance or trace file"]
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if provenance_validator is not None:
        errors += [f"provenance schema: {e.message}" for e in provenance_validator.iter_errors(provenance)]
        if errors:
            return errors
    for key in ("base_commit", "head_commit", "selection_status"):
        if provenance[key] != result[key]:
            errors.append(f"{key} differs from provenance")
    block = provenance["selection_inventory"]
    inventory = inventory_ids(block)
    if digest(inventory) != block["sha256"] or len(inventory) != block["count"]:
        errors.append(f"selection inventory {block['path']} does not match its recorded hash")
    if result["total_tests"] != len(inventory):
        errors.append("total_tests differs from the selection inventory size")
    outside = set(ids) - inventory
    if outside:
        errors.append(f"{len(outside)} selected IDs are not in the selection inventory")
    if (provenance["selection_status"] == "complete") != (not provenance["partial_reasons"]):
        errors.append("selection_status disagrees with partial_reasons")
    if result["selection_status"] == "partial" and set(ids) != inventory:
        errors.append("a partial result must select the full inventory")

    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    if set(trace["tests"]) != set(ids):
        errors.append("trace does not list exactly the selected tests")
    reasons = {t["test_id"]: t["reason"] for t in tests}
    for test, entry in trace["tests"].items():
        if entry["reason"] != reasons.get(test) or not entry["evidence"]:
            errors.append(f"trace reason or evidence missing for {test}")
            break
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ROOT / "dynamic-selection")
    args = parser.parse_args()
    schema = json.loads((args.directory / "dynamic-selection.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    provenance_schema = args.directory / "dynamic-selection-provenance.schema.json"
    provenance_validator = (Draft202012Validator(json.loads(provenance_schema.read_text(encoding="utf-8")))
                            if provenance_schema.exists() else None)
    files = sorted(p for p in args.directory.glob("fix-*.json") if p.stem.count(".") == 0 and "schema" not in p.name)
    failed = 0
    for path in files:
        errors = check(path, validator, provenance_validator)
        print(f"{'FAIL' if errors else 'ok  '} {path.name}")
        for error in errors:
            print(f"     {error}")
        failed += bool(errors)
    print(f"{len(files) - failed}/{len(files)} passed")
    return 1 if failed or not files else 0


if __name__ == "__main__":
    sys.exit(main())
