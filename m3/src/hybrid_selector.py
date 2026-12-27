
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ARMS = {
    "A": {"static": False, "fallback": False},
    "B": {"static": False, "fallback": True},
    "C": {"static": True, "fallback": False},
    "D": {"static": True, "fallback": True},
}

SCHEMA_VERSION = "m3-selection/2-draft"

# What to do when a selection is not execution safe. The choice between the two
# is a team policy that is still pending; both never dispatch a partial list.
INCOMPLETE_POLICIES = ("full-suite", "refuse")
EXIT_REFUSED = 3

DEFAULT_OUTPUT_DIR = ROOT / "src" / "output"
DEFAULT_STATIC_FILE = DEFAULT_OUTPUT_DIR / "selected_tests.json"
DEFAULT_PATH_MAP_FILE = DEFAULT_OUTPUT_DIR / "path_test_map.json"

DEFAULT_M4_DIR = ROOT / "experiments" / "m4" / "dynamic-selection"
DEFAULT_INVENTORY_DIR = (
    ROOT / "experiments" / "m4" / "revision-data" / "inventories"
)


# =========================================================
# 1. TEST ID NORMALIZATION
# =========================================================

def normalize_test_id(test_id):
    """
    Preserve the exact pytest node ID format.

    Example:
    tests/test_black.py::BlackTestCase::test_example

    Do NOT convert it to:
    tests.test_black::BlackTestCase::test_example
    """

    if not isinstance(test_id, str):
        raise ValueError("Test ID must be a string.")

    # Only the path part is normalized: parameter IDs may contain backslashes.
    path, separator, name = test_id.strip().partition("::")
    path = path.replace("\\", "/")

    while path.startswith("./"):
        path = path[2:]

    return path + separator + name


# =========================================================
# 2. JSON LOADING
# =========================================================

def load_json(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(
            f"Input file not found: {file_path}"
        )

    try:
        with open(file_path, "r", encoding="utf-8-sig") as file:
            return json.load(file)

    except json.JSONDecodeError as error:
        raise ValueError(
            f"Invalid JSON file: {file_path}\n"
            f"Line {error.lineno}, column {error.colno}: {error.msg}"
        )


def load_source(file_path, source_name):

    try:
        data = load_json(file_path)

        if not isinstance(data, dict):
            raise ValueError(
                f"{source_name}: JSON must contain an object."
            )

        print(f"{source_name}: loaded successfully.")

        return {
            "available": True,
            "data": data,
            "error": None,
        }

    except (FileNotFoundError, ValueError) as error:

        print(f"{source_name}: unavailable.")
        print(error)

        return {
            "available": False,
            "data": None,
            "error": str(error),
        }


# =========================================================
# 3. TEST DATA VALIDATION
# =========================================================

def validate_selected_tests(data, source_name):

    if not isinstance(data, dict):
        raise ValueError(
            f"{source_name}: JSON must contain an object."
        )

    if "selected_tests" not in data:
        raise ValueError(
            f"{source_name}: Missing 'selected_tests' field."
        )

    items = data["selected_tests"]

    if not isinstance(items, list):
        raise ValueError(
            f"{source_name}: selected_tests must be a list."
        )

    for index, item in enumerate(items):

        if isinstance(item, str):
            test_id = item

        elif isinstance(item, dict):
            test_id = item.get("test_id")

        else:
            raise ValueError(
                f"{source_name}: Invalid test entry at index {index}."
            )

        if not isinstance(test_id, str) or not test_id.strip():
            raise ValueError(
                f"{source_name}: Invalid test_id at index {index}."
            )

        test_id = normalize_test_id(test_id)

        if "::" not in test_id:
            raise ValueError(
                f"{source_name}: Invalid pytest node ID: {test_id}"
            )

    ids = [
        normalize_test_id(item if isinstance(item, str) else item["test_id"])
        for item in items
    ]

    if len(ids) != len(set(ids)):
        raise ValueError(
            f"{source_name}: selected_tests contains duplicate IDs."
        )

    for field in ("base_commit", "head_commit"):

        value = data.get(field)

        if value is not None and not isinstance(value, str):
            raise ValueError(
                f"{source_name}: {field} must be a string."
            )

    declared_count = data.get("selected_tests_count")

    if declared_count is not None:
        if declared_count != len(items):
            raise ValueError(
                f"{source_name}: selected_tests_count mismatch. "
                f"Declared={declared_count}, actual={len(items)}"
            )

    return True


# =========================================================
# 4. COMMIT VALIDATION
# =========================================================

def validate_commit_sha(value, field_name):

    if not isinstance(value, str):
        raise ValueError(
            f"Invalid or missing {field_name}."
        )

    value = value.strip().lower()

    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError(
            f"{field_name} must be a full 40-character Git SHA."
        )

    return value


def validate_commit_compatibility(m4_data, static_data):

    for field in ("base_commit", "head_commit"):

        m4_commit = validate_commit_sha(
            m4_data.get(field),
            f"M4 {field}",
        )

        static_commit = validate_commit_sha(
            static_data.get(field),
            f"Static {field}",
        )

        if m4_commit != static_commit:
            raise ValueError(
                f"Commit mismatch for '{field}'.\n"
                f"M4: {m4_commit}\n"
                f"Static: {static_commit}"
            )

    return True


# =========================================================
# 5. INVENTORY LOADING AND COUNT VALIDATION
# =========================================================

def load_inventory(inventory_file):

    inventory_file = Path(inventory_file)

    if not inventory_file.is_file():
        raise FileNotFoundError(
            f"Inventory file not found: {inventory_file}"
        )

    raw_content = inventory_file.read_text(
        encoding="utf-8-sig"
    )

    test_ids = []

    for line in raw_content.splitlines():

        test_id = normalize_test_id(line)

        if not test_id:
            continue

        if "::" not in test_id:
            raise ValueError(
                f"Invalid test ID in inventory: {test_id}"
            )

        test_ids.append(test_id)

    if not test_ids:
        raise ValueError("Inventory contains zero tests.")

    if len(test_ids) != len(set(test_ids)):
        raise ValueError(
            "Inventory contains duplicate test IDs."
        )

    return set(test_ids)


def inventory_sha256(test_ids):
    """M4's inventory identity: sorted IDs, LF separated, final newline."""

    content = "".join(f"{test_id}\n" for test_id in sorted(test_ids))

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def validate_inventory_file(
    inventory_file,
    inventory_metadata,
    inventory_name,
):

    if not isinstance(inventory_metadata, dict):
        raise ValueError(
            f"{inventory_name}: Invalid inventory metadata."
        )

    if not Path(inventory_file).is_file():
        raise FileNotFoundError(
            f"{inventory_name} file not found: {inventory_file}"
        )

    inventory_tests = load_inventory(inventory_file)

    expected_count = inventory_metadata.get("count")

    if expected_count is None:
        raise ValueError(
            f"{inventory_name}: Missing inventory count."
        )

    if len(inventory_tests) != expected_count:
        raise ValueError(
            f"{inventory_name} count mismatch.\n"
            f"Expected: {expected_count}\n"
            f"Actual:   {len(inventory_tests)}"
        )

    actual_hash = inventory_sha256(inventory_tests)

    if inventory_metadata.get("sha256") != actual_hash:
        raise ValueError(
            f"{inventory_name} SHA256 mismatch.\n"
            f"Expected: {inventory_metadata.get('sha256')}\n"
            f"Actual:   {actual_hash}"
        )

    return {
        "count": len(inventory_tests),
        "sha256": actual_hash,
        "tests": inventory_tests,
    }


def load_trusted_head_inventory(m4_data, provenance, inventory_dir):
    """Head inventory when its revision and hash check out, else empty."""

    try:
        head = validate_commit_sha(m4_data.get("head_commit"), "head_commit")

        if provenance.get("head_commit") != head:
            return set()

        return validate_inventory_file(
            Path(inventory_dir) / f"{head}.txt",
            provenance.get("head_inventory"),
            "Head Inventory",
        )["tests"]

    except (ValueError, FileNotFoundError):
        return set()


def load_fallback_inventory(
    head_commit,
    provenance,
    inventory_dir,
    inventory_file=None,
):
    """
    Return (test_ids, hash_verified) for the full-suite fallback.

    A provenance hash that does not match rejects the file. With no
    provenance at all the inventory is still run, but marked unverified.
    """

    try:
        head = validate_commit_sha(head_commit, "head_commit")
        path = Path(inventory_file or Path(inventory_dir) / f"{head}.txt")
        metadata = (provenance or {}).get("head_inventory")

        if metadata and provenance.get("head_commit") == head:
            checked = validate_inventory_file(path, metadata, "Head Inventory")
            return checked["tests"], True

        return load_inventory(path), False

    except (ValueError, FileNotFoundError) as error:
        print("Fallback inventory unavailable:", error)
        return set(), False


def validate_m4_provenance(
    provenance,
    m4_data,
    inventory_dir,
):

    if not isinstance(provenance, dict):
        raise ValueError(
            "M4 provenance must contain a JSON object."
        )

    print("\nValidating M4 provenance...")

    # -----------------------------------------------------
    # Commit validation
    # -----------------------------------------------------

    base_commit = validate_commit_sha(
        m4_data.get("base_commit"),
        "M4 base_commit",
    )

    head_commit = validate_commit_sha(
        m4_data.get("head_commit"),
        "M4 head_commit",
    )

    provenance_base = validate_commit_sha(
        provenance.get("base_commit"),
        "Provenance base_commit",
    )

    provenance_head = validate_commit_sha(
        provenance.get("head_commit"),
        "Provenance head_commit",
    )

    if base_commit != provenance_base:
        raise ValueError(
            "M4 Result and Provenance base_commit mismatch."
        )

    if head_commit != provenance_head:
        raise ValueError(
            "M4 Result and Provenance head_commit mismatch."
        )

    # -----------------------------------------------------
    # Snapshot validation
    # -----------------------------------------------------

    snapshot = provenance.get("snapshot")

    if not isinstance(snapshot, dict):
        raise ValueError(
            "Provenance snapshot information is missing."
        )

    snapshot_id = snapshot.get("snapshot_id")
    snapshot_commit = snapshot.get("commit_sha")
    docker_digest = snapshot.get("docker_image_digest")
    production_scope = snapshot.get("production_scope")

    if not snapshot_id:
        raise ValueError("Missing snapshot_id.")

    snapshot_commit = validate_commit_sha(
        snapshot_commit,
        "snapshot.commit_sha",
    )

    if snapshot_commit != base_commit:
        raise ValueError(
            "Snapshot revision does not match Base commit.\n"
            f"Snapshot: {snapshot_commit}\n"
            f"Base:     {base_commit}"
        )

    if not isinstance(docker_digest, str) or not re.fullmatch(
        r"sha256:[0-9a-fA-F]{64}",
        docker_digest,
    ):
        raise ValueError(
            "Invalid or missing Docker image digest."
        )

    if not isinstance(production_scope, list) or not production_scope:
        raise ValueError(
            "Missing or invalid snapshot production_scope."
        )

    # -----------------------------------------------------
    # Inventory metadata
    # -----------------------------------------------------

    base_inventory_metadata = provenance.get("base_inventory")
    head_inventory_metadata = provenance.get("head_inventory")
    selection_inventory_metadata = provenance.get(
        "selection_inventory"
    )

    if not isinstance(base_inventory_metadata, dict):
        raise ValueError("Missing base_inventory metadata.")

    if not isinstance(head_inventory_metadata, dict):
        raise ValueError("Missing head_inventory metadata.")

    if not isinstance(selection_inventory_metadata, dict):
        raise ValueError("Missing selection_inventory metadata.")

    base_inventory_file = (
        Path(inventory_dir) / f"{base_commit}.txt"
    )

    head_inventory_file = (
        Path(inventory_dir) / f"{head_commit}.txt"
    )

    base_inventory = validate_inventory_file(
        base_inventory_file,
        base_inventory_metadata,
        "Base Inventory",
    )

    head_inventory = validate_inventory_file(
        head_inventory_file,
        head_inventory_metadata,
        "Head Inventory",
    )

    # -----------------------------------------------------
    # M4 selection inventory count must equal Head Inventory
    # -----------------------------------------------------

    selection_count = selection_inventory_metadata.get("count")

    if selection_count != head_inventory["count"]:
        raise ValueError(
            "M4 selection inventory count does not match "
            "Head Inventory.\n"
            f"M4 selection count: {selection_count}\n"
            f"Head Inventory count: {head_inventory['count']}"
        )

    # -----------------------------------------------------
    # M4 selected tests must exist in Head Inventory
    # -----------------------------------------------------

    m4_selected = extract_tests(m4_data)

    invalid_tests = sorted(
        set(m4_selected) - head_inventory["tests"]
    )

    if invalid_tests:
        preview = "\n".join(invalid_tests[:10])

        raise ValueError(
            "M4 selected tests are not present in Head Inventory.\n"
            f"Invalid count: {len(invalid_tests)}\n"
            f"Examples:\n{preview}"
        )

    # -----------------------------------------------------
    # M4 result count
    # -----------------------------------------------------

    total_tests = m4_data.get("total_tests")

    if total_tests is not None:
        if total_tests != head_inventory["count"]:
            raise ValueError(
                "M4 total_tests does not match Head Inventory.\n"
                f"M4 total_tests: {total_tests}\n"
                f"Inventory count: {head_inventory['count']}"
            )

    print("M4 Provenance: VALID")
    print("Snapshot ID:", snapshot_id)
    print("Snapshot revision:", snapshot_commit)
    print("Docker digest:", docker_digest)
    print("Base Inventory:", base_inventory["count"])
    print("Head Inventory:", head_inventory["count"])
    print("Inventory validation: count and SHA256")

    return {
        "snapshot_id": snapshot_id,
        "snapshot_commit": snapshot_commit,
        "docker_image_digest": docker_digest,
        "production_scope": production_scope,
        "base_inventory": {
            "count": base_inventory["count"],
            "sha256": base_inventory["sha256"],
        },
        "head_inventory": {
            "count": head_inventory["count"],
            "sha256": head_inventory["sha256"],
        },
        "tests": head_inventory["tests"],
        "changes": provenance.get("changes", []),
        "file_level_fallback": provenance.get(
            "file_level_fallback", []
        ),
        "full_suite_fallback": provenance.get(
            "full_suite_fallback", []
        ),
        "mandatory_fallback": provenance.get(
            "mandatory_fallback", []
        ),
        "new_tests_at_head": provenance.get(
            "new_tests_at_head", []
        ),
        "partial_reasons": provenance.get(
            "partial_reasons", []
        ),
        "counts_by_reason": provenance.get(
            "counts_by_reason", {}
        ),
    }


# =========================================================
# 6. TEST EXTRACTION
# =========================================================

def extract_tests(data):

    result = {}

    for item in data.get("selected_tests", []):

        if isinstance(item, dict):

            test_id = normalize_test_id(item.get("test_id"))

            test_name = item.get("test_name")
            test_file = item.get("test_file")

            reasons = (
                item.get("reason_codes")
                or item.get("reason_code")
                or item.get("reason")
                or item.get("selection_method")
            )

            if isinstance(reasons, str):
                reasons = [reasons]

            if not isinstance(reasons, list):
                reasons = []
                
            reasons = [
                str(reason).strip()
                for reason in reasons
                if isinstance(reason, str) and reason.strip()
            ]

            distance = item.get("distance")

        else:

            test_id = normalize_test_id(item)

            test_name = None
            test_file = None
            reasons = []
            distance = None

        if not test_id:
            continue

        if test_id not in result:

            result[test_id] = {
                "test_name": test_name,
                "test_file": test_file,
                "reason_codes": list(reasons),
                "distance": distance,
            }

        else:

            existing = result[test_id]

            for reason in reasons:
                if reason not in existing["reason_codes"]:
                    existing["reason_codes"].append(reason)

    return result


# =========================================================
# 7. PROVENANCE REASON HELPERS
# =========================================================

def extract_provenance_test_ids(items):

    result = set()

    if not isinstance(items, list):
        return result

    for item in items:

        if isinstance(item, str):
            test_id = item

        elif isinstance(item, dict):
            test_id = item.get("test_id")

        else:
            continue

        if isinstance(test_id, str) and test_id.strip():
            result.add(normalize_test_id(test_id))

    return result


def apply_m4_provenance_reasons(m4_tests, provenance_info):

    mandatory_tests = extract_provenance_test_ids(
        provenance_info.get("mandatory_fallback")
    )

    new_tests = extract_provenance_test_ids(
        provenance_info.get("new_tests_at_head")
    )

    for test_id, metadata in m4_tests.items():

        reasons = metadata["reason_codes"]

        if test_id in mandatory_tests:
            if "NO_TRUSTED_FOOTPRINT" not in reasons:
                reasons.append("NO_TRUSTED_FOOTPRINT")

        if test_id in new_tests:
            if "NEW_TEST_AT_HEAD" not in reasons:
                reasons.append("NEW_TEST_AT_HEAD")

        if not reasons:
            reasons.append("DYNAMIC_COVERAGE")

    return m4_tests


# =========================================================
# 8. TEST METADATA
# =========================================================

def build_test_metadata(test_id, m4_tests, static_tests):

    metadata = {}

    if test_id in m4_tests:
        metadata.update(m4_tests[test_id])

    if test_id in static_tests:

        static_metadata = static_tests[test_id]

        for key, value in static_metadata.items():

            if metadata.get(key) is None:
                metadata[key] = value

    test_name = metadata.get("test_name")

    if not test_name:
        test_name = test_id.split("::")[-1]

    # Repository-relative: M2 resolves it inside its own container.
    test_file = test_id.split("::", 1)[0]

    return {
        "test_id": test_id,
        "test_name": test_name,
        "test_file": test_file,
    }


# =========================================================
# 9. PER-TEST REASONS AND SOURCES
# =========================================================

def build_test_reason(test_id, m4_tests, static_tests):

    reasons = []
    sources = []

    if test_id in static_tests:

        sources.append("STATIC")

        static_reasons = static_tests[test_id].get(
            "reason_codes", []
        )

        if static_reasons:
            reasons.extend(static_reasons)
        else:
            reasons.append("STATIC_DEPENDENCY")

    if test_id in m4_tests:

        sources.append("DYNAMIC")

        dynamic_reasons = m4_tests[test_id].get(
            "reason_codes", []
        )

        if dynamic_reasons:
            reasons.extend(dynamic_reasons)
        else:
            reasons.append("DYNAMIC_COVERAGE")

    return (
        list(dict.fromkeys(reasons)),
        list(dict.fromkeys(sources)),
    )


# =========================================================
# 10. CHANGED FILE CLASSIFICATION
# =========================================================

def files_needing_mapping(m4_data, provenance_info):
    """Changed files that a fallback must account for."""

    categories = {}

    for change in (provenance_info or {}).get("changes", []):
        for key in ("old_path", "new_path"):
            if change.get(key):
                categories[change[key]] = change.get("category")

    required = []

    for changed_file in m4_data.get("changed_files", []):

        path = changed_file.replace("\\", "/")
        category = categories.get(path)

        if category is None:

            if path.startswith("tests/"):
                category = "test"
            elif path.startswith("docs/") or path.endswith((".md", ".rst")):
                category = "ignored"
            else:
                category = "production"

        # Changed tests are selected by the changed-test rule.
        if not path.startswith("tests/") and category != "ignored":
            required.append(path)

    return required


# =========================================================
# 11. PATH-BASED FALLBACK
# =========================================================

def collect_path_fallback(
    m4_data,
    path_map_file,
    head_inventory,
    provenance_info=None,
):
    """
    Return (tests, report). Tests come from the verified Head Inventory, so
    no checkout or pytest collection is needed. report["sufficient"] is True
    only when every relevant changed file is mapped to existing tests.
    """

    path_map = load_json(path_map_file)

    if not isinstance(path_map, dict):
        raise ValueError(
            "Path test map must be a JSON object."
        )

    if not isinstance(m4_data.get("changed_files", []), list):
        raise ValueError(
            "M4 changed_files must be a list."
        )

    tests_by_file = {}

    for test_id in head_inventory:
        tests_by_file.setdefault(test_id.split("::", 1)[0], []).append(test_id)

    required = files_needing_mapping(m4_data, provenance_info)

    report = {
        "path_map_sha256": hashlib.sha256(
            Path(path_map_file).read_bytes()
        ).hexdigest(),
        "changed_files_in_scope": required,
        "mapped_files": {},
        "unmapped_files": [],
        "invalid_entries": [],
    }

    selected = set()

    for changed_file in required:

        entries = path_map.get(changed_file)

        if not isinstance(entries, list) or not entries:
            report["unmapped_files"].append(changed_file)
            continue

        for test_file in entries:

            if not isinstance(test_file, str) or (
                test_file.replace("\\", "/") not in tests_by_file
            ):
                report["invalid_entries"].append(
                    {"source": changed_file, "entry": test_file}
                )
                continue

            test_file = test_file.replace("\\", "/")
            report["mapped_files"].setdefault(changed_file, []).append(
                test_file
            )
            selected.update(tests_by_file[test_file])

    report["sufficient"] = bool(selected) and not (
        report["unmapped_files"] or report["invalid_entries"]
    )
    report["collected_test_ids"] = sorted(selected)

    result = {
        test_id: {
            "test_id": test_id,
            "test_name": test_id.split("::")[-1],
            "test_file": test_id.split("::", 1)[0],
            "reason_codes": ["PATH_BASED_FALLBACK"],
            "selection_sources": ["PATH_FALLBACK"],
            "distance": None,
        }
        for test_id in sorted(selected)
    }

    return result, report


# =========================================================
# 12. FULL TEST SUITE FALLBACK
# =========================================================

def collect_full_test_suite(head_inventory):

    print(
        "Fallback Tier 2: using the canonical Head Inventory."
    )

    result = {}

    for test_id in sorted(head_inventory):

        test_file = test_id.split("::", 1)[0]

        result[test_id] = {
            "test_id": test_id,
            "test_name": test_id.split("::")[-1],
            "test_file": test_file,
            "reason_codes": [
                "FULL_SUITE_FALLBACK"
            ],
            "selection_sources": [
                "FULL_SUITE_FALLBACK"
            ],
            "distance": None,
        }

    return result


# =========================================================
# 13. HYBRID UNION
# =========================================================

def build_hybrid_tests(
    m4_tests,
    static_tests,
):

    final_ids = set(m4_tests) | set(static_tests)

    selected_tests = []

    for test_id in sorted(final_ids):

        metadata = build_test_metadata(
            test_id,
            m4_tests,
            static_tests,
        )

        reasons, sources = build_test_reason(
            test_id,
            m4_tests,
            static_tests,
        )

        selected_tests.append({
            **metadata,
            "selection_sources": sources,
            "reason_codes": reasons,
            "distance": static_tests.get(
                test_id, {}
            ).get("distance"),
        })

    return selected_tests


def merge_fallback_tests(selected_tests, fallback_tests):

    merged = {
        item["test_id"]: item
        for item in selected_tests
    }

    for test_id, metadata in fallback_tests.items():

        if test_id not in merged:

            merged[test_id] = metadata

        else:

            existing = merged[test_id]

            for reason in metadata.get("reason_codes", []):

                if reason not in existing["reason_codes"]:
                    existing["reason_codes"].append(reason)

            for source in metadata.get("selection_sources", []):

                if source not in existing["selection_sources"]:
                    existing["selection_sources"].append(source)

    return [
        merged[test_id]
        for test_id in sorted(merged)
    ]


# =========================================================
# 14. COMPLETENESS
# =========================================================

def determine_completeness(
    m4_source,
    static_source,
    m4_data,
    static_data,
    provenance_info,
    validation_error=None,
):

    reasons = []
    
    

    if not m4_source["available"]:
        reasons.append(
            "M4 input is unavailable or invalid."
        )

    if not static_source["available"]:
        reasons.append(
            "Static input is unavailable or invalid."
        )

    if validation_error:
        reasons.append(validation_error)

    if m4_source["available"]:

        m4_status = str(
            m4_data.get("selection_status", "")
        ).lower()

        if m4_status != "complete":
            reasons.append(
                f"M4 selection status is '{m4_status or 'missing'}'."
            )

    if static_source["available"]:

        static_status = str(
            static_data.get("selection_status", "")
        ).lower()

        if static_status != "complete":
            reasons.append(
                "Static selection status is "
                f"'{static_status or 'missing'}'."
            )

    if provenance_info:

        partial_reasons = provenance_info.get(
            "partial_reasons", []
        )

        if partial_reasons:
            reasons.append(
                "M4 provenance contains partial reasons."
            )

    status = "complete" if not reasons else "partial"

    return {
        "status": status,
        "reasons": list(dict.fromkeys(reasons)),
        "reason": (
            "; ".join(dict.fromkeys(reasons))
            if reasons
            else None
        ),
    }


# =========================================================
# 15. PER-TEST DECISIONS
# =========================================================

def build_decisions(
    head_inventory,
    selected_tests,
    completeness,
    fallback_tier,
):
    """One explicit decision for every test of the head inventory."""

    selected = {item["test_id"]: item for item in selected_tests}
    decisions = []

    for test_id in sorted(head_inventory):

        item = selected.get(test_id)
        sources = item["selection_sources"] if item else []

        if not item:
            decision = "SKIP"
        elif {"STATIC", "DYNAMIC"} & set(sources):
            decision = "RUN"
        else:
            decision = "RUN_FALLBACK"

        decisions.append({
            "test_id": test_id,
            "decision": decision,
            "evidence_sources": sources,
            "reason_codes": (
                item["reason_codes"] if item else ["NO_SELECTING_EVIDENCE"]
            ),
            "static_distance": item.get("distance") if item else None,
            "fallback_tier": (
                fallback_tier if decision == "RUN_FALLBACK" else None
            ),
            "analysis_completeness": completeness,
        })

    return decisions


# =========================================================
# 15b. EXECUTION HANDOFF
# =========================================================


def plan_execution(policy, safe, candidates, inventory, verified, blocker):
    """
    Never dispatch a partial candidate list when execution is unsafe.

    Safe selection:
        DISPATCH_SELECTION

    Unsafe selection:
        full-suite policy + verified inventory -> DISPATCH_FULL_SUITE
        otherwise -> REFUSE
    """

    if blocker:
        return "REFUSE", [], [blocker]

    if policy not in INCOMPLETE_POLICIES:
        return "REFUSE", [], ["INVALID_INCOMPLETE_POLICY"]

    inventory_ids = set(inventory or [])
    candidate_ids = set(candidates or [])

    if not inventory_ids or not verified:
        return "REFUSE", [], ["NO_VERIFIED_HEAD_INVENTORY"]

    if len(candidates or []) != len(candidate_ids):
        return "REFUSE", [], ["DUPLICATE_CANDIDATE_IDS"]

    invalid_tests = candidate_ids - inventory_ids

    if invalid_tests:
        return "REFUSE", [], ["CANDIDATES_OUTSIDE_HEAD_INVENTORY"]

    # Unsafe evidence must NEVER dispatch a partial selection.
    if not safe:
        if policy == "refuse":
            return "REFUSE", [], ["INCOMPLETE_EVIDENCE"]

        return (
            "DISPATCH_FULL_SUITE",
            sorted(inventory_ids),
            ["INCOMPLETE_SELECTION_EXPANDED_TO_FULL_SUITE"],
        )

    if not candidate_ids:
        return "REFUSE", [], ["EMPTY_CANDIDATE_SELECTION"]

    # A complete candidate set equal to the inventory is a full-suite run.
    if candidate_ids == inventory_ids:
        return (
            "DISPATCH_FULL_SUITE",
            sorted(inventory_ids),
            ["SELECTED_CANDIDATES_EQUAL_HEAD_INVENTORY"],
        )

    return (
        "DISPATCH_SELECTION",
        sorted(candidate_ids),
        ["VALIDATED_SELECTION"],
    )

def reconcile_ids(ids, inventory):
    """Counts M2 and M5 need to trust a list of node IDs."""

    ids = list(ids)
    unique = set(ids)

    return {
        "total": len(ids),
        "unique": len(unique),
        "duplicates": sorted({i for i in unique if ids.count(i) > 1}),
        "unresolved": sorted(unique - set(inventory)),
    }


def write_ids(path, ids):
    path.write_text(
        "".join(f"{test_id}\n" for test_id in ids),
        encoding="utf-8",
        newline="\n",
    )


# =========================================================
# 16. HYBRID RUNNER
# =========================================================

def run_hybrid(
    arm,
    m4_file,
    static_file,
    output_dir,
    path_map_file,
    provenance_file=None,
    inventory_dir=DEFAULT_INVENTORY_DIR,
    inventory_file=None,
    head_commit=None,
    base_commit=None,
    incomplete_policy="full-suite",
    static_failure=None,
):

    requested_head = head_commit
    requested_base = base_commit

    if incomplete_policy not in INCOMPLETE_POLICIES:
        raise ValueError(f"Unknown incomplete policy: {incomplete_policy}")

    if arm not in ARMS:
        raise ValueError(f"Unknown arm: {arm}")

    use_static = ARMS[arm]["static"]
    use_fallback = ARMS[arm]["fallback"]

    start_time = time.perf_counter()

    print("\n" + "=" * 60)
    print("HYBRID SELECTION ENGINE")
    print("=" * 60)

    print("Arm:", arm)
    print(
        "Fallback:",
        "ON" if use_fallback else "OFF",
    )

    output_dir = Path(output_dir)
    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # A failure below must not leave an older dispatch list behind.
    for name in ("selected_ids.txt", "candidate_ids.txt",
                 "hybrid_results.json", "id_reconciliation.json"):
        (output_dir / name).unlink(missing_ok=True)

    m4_source = load_source(
        m4_file,
        "M4",
    )

    if use_static and static_failure:

        static_source = {
            "available": False, "data": None, "error": static_failure,
        }

    elif use_static:

        static_source = load_source(
            static_file,
            "Static Analysis",
        )

    else:

        # Coverage-only arms (A, B) never read static evidence.
        static_source = {"available": False, "data": None, "error": None}

    m4_data = m4_source["data"] or {}
    static_data = static_source["data"] or {}

    for source, data, name in (
        (m4_source, m4_data, "M4"),
        (static_source, static_data, "Static Analysis"),
    ):

        if not source["available"]:
            continue

        try:
            validate_selected_tests(data, name)

        except ValueError as error:
            print(error)
            source.update(available=False, error=str(error))
            data.clear()

    # -----------------------------------------------------
    # Resolve provenance file
    # -----------------------------------------------------

    if provenance_file is None:

        m4_path = Path(m4_file)

        if m4_path.name.endswith(".json"):
            provenance_file = m4_path.with_name(
                m4_path.stem + ".provenance.json"
            )

    provenance_source = {
        "available": False,
        "data": None,
        "error": None,
    }

    if provenance_file:

        provenance_source = load_source(
            provenance_file,
            "M4 Provenance",
        )

    # -----------------------------------------------------
    # Commit validation
    # -----------------------------------------------------

    commit_error = None

    if m4_source["available"] and static_source["available"]:

        try:
            validate_commit_compatibility(
                m4_data,
                static_data,
            )

        except ValueError as error:
            commit_error = str(error)

    # -----------------------------------------------------
    # Provenance and Inventory validation
    # -----------------------------------------------------

    provenance_info = None
    head_inventory = set()

    validation_error = None

    # M4 evidence and the inventory are validated on their own, so a broken
    # static result can still fall back to the trusted full suite.
    if not m4_source["available"]:
        validation_error = "M4 result is unavailable."

    elif not provenance_source["available"]:
        validation_error = "M4 provenance is unavailable or invalid."

    else:

        try:

            provenance_info = validate_m4_provenance(
                provenance_source["data"],
                m4_data,
                inventory_dir,
            )

            head_inventory = provenance_info["tests"]

            if inventory_file:

                explicit_inventory = validate_inventory_file(
                    inventory_file,
                    provenance_info["head_inventory"],
                    "Explicit Head Inventory",
                )

                head_inventory = explicit_inventory["tests"]

        except (ValueError, FileNotFoundError) as error:
            validation_error = str(error)

            # E.g. a stale snapshot: coverage is unusable, but a hash-verified
            # head inventory still allows the full suite to run.
            head_inventory = load_trusted_head_inventory(
                m4_data, provenance_source["data"], inventory_dir
            )

    if not validation_error and use_static:

        if commit_error:
            # Evidence for another revision: never narrow the selection.
            validation_error = commit_error

        elif not static_source["available"]:
            validation_error = "Static result is unavailable."
            if static_failure:
                validation_error += f" ({static_failure})"

    # -----------------------------------------------------
    # Revision identity
    # -----------------------------------------------------

    # Checked even when something else already failed: an inventory of another
    # head must never stand in for the requested one.
    revision_errors = []
    execution_blocker = None
    static_values = static_data if static_source["available"] else {}

    for field, requested in (
        ("base_commit", requested_base),
        ("head_commit", requested_head),
    ):
        for name, data in (("M4", m4_data), ("Static", static_values)):
            value = data.get(field)
            if requested and value and value != requested:
                revision_errors.append(
                    f"Commit mismatch: {name} {field} {value} is not the "
                    f"requested {requested}."
                )

    if requested_head and m4_data.get("head_commit") not in (None, requested_head):
        head_inventory = set()
        provenance_info = None

    if commit_error and not requested_head:
        # Two sources disagree and nothing says which head will be run.
        execution_blocker = "COMMIT_MISMATCH"

    if revision_errors:
        validation_error = validation_error or revision_errors[0]

    if (
        not validation_error
        and static_source["available"]
        and static_data.get("inventory_sha256")
        and head_inventory
        and static_data["inventory_sha256"] != inventory_sha256(head_inventory)
    ):
        validation_error = (
            "Static evidence was built from a different head inventory."
        )

    # Without usable M4 evidence, fallback still needs the list of tests.
    inventory_verified = bool(head_inventory)

    if use_fallback and not head_inventory:

        head_inventory, inventory_verified = load_fallback_inventory(
            requested_head
            or m4_data.get("head_commit")
            or static_data.get("head_commit"),
            provenance_source["data"],
            inventory_dir,
            inventory_file,
        )

    # -----------------------------------------------------
    # Extract tests
    # -----------------------------------------------------

    m4_tests = {}
    static_tests = {}

    if m4_source["available"]:
        m4_tests = extract_tests(m4_data)

    if static_source["available"]:
        static_tests = extract_tests(static_data)

    # -----------------------------------------------------
    # Validate selected tests against Head Inventory
    # -----------------------------------------------------

    rejected_static_tests = []

    if not validation_error and head_inventory:

        invalid_static_tests = sorted(
            set(static_tests) - head_inventory
        )

        if invalid_static_tests:

            rejected_static_tests = invalid_static_tests

            # Remove only invalid Static tests.
            # Keep valid Static tests and all valid M4 tests.
            for test_id in invalid_static_tests:
                static_tests.pop(test_id, None)

            print(
                "\nWARNING: Some Static tests are not present "
                "in the canonical Head Inventory."
            )

            print(
                "Rejected Static tests:",
                len(rejected_static_tests),
            )

            for test_id in rejected_static_tests[:10]:
                print(" -", test_id)

    # -----------------------------------------------------
    # M4 provenance reasons
    # -----------------------------------------------------

    if not validation_error and provenance_info:

        m4_tests = apply_m4_provenance_reasons(
            m4_tests,
            provenance_info,
        )

    # -----------------------------------------------------
    # Full suite fallback declared by M4
    # -----------------------------------------------------

    m4_full_suite_fallback = False

    if provenance_info:

        m4_full_suite_fallback = bool(
            provenance_info.get("full_suite_fallback")
        )

    # -----------------------------------------------------
    # Do not merge incompatible evidence
    # -----------------------------------------------------

    evidence_valid = (
        m4_source["available"]
        and (static_source["available"] or not use_static)
        and provenance_source["available"]
        and validation_error is None
    )

    if not evidence_valid:

        m4_tests = {}
        static_tests = {}

    # -----------------------------------------------------
    # Hybrid union
    # -----------------------------------------------------

    selected_tests = build_hybrid_tests(
        m4_tests,
        static_tests,
    )

    if evidence_valid and m4_full_suite_fallback:

        full_tests = collect_full_test_suite(
            head_inventory
        )

        selected_tests = merge_fallback_tests(
            selected_tests,
            full_tests,
        )

    # -----------------------------------------------------
    # Arm D: Path fallback, then full suite fallback
    # -----------------------------------------------------

    fallback_used = False
    fallback_tier = None
    fallback_reason = None

    completeness = determine_completeness(
        m4_source,
        static_source if use_static else {"available": True},
        m4_data,
        static_data if use_static else {"selection_status": "complete"},
        provenance_info,
        validation_error,
    )

    # Rejected Static tests make the analysis partial.
    # They do not invalidate the valid M4 evidence.

    if rejected_static_tests:

        completeness["reasons"].append(
            f"{len(rejected_static_tests)} Static tests were "
            "excluded because they were not present in "
            "the canonical Head Inventory."
        )

        completeness["status"] = "partial"

        completeness["reason"] = "; ".join(
            completeness["reasons"]
        )

    evidence_is_incomplete = (
        not evidence_valid
        or completeness["status"] != "complete"
        or not selected_tests
    )

    path_report = None

    if use_fallback and evidence_is_incomplete:

        fallback_used = True

        fallback_reason = (
            validation_error
            or completeness["reason"]
            or "Selection evidence is incomplete."
        )

        print("\nFallback activated.")
        print("Reason:", fallback_reason)

        if not head_inventory:

            raise ValueError(
                "Fallback cannot run safely because "
                "the canonical Head Inventory is unavailable."
            )

        path_tests = {}

        # A path map cannot repair invalid evidence or M4 partial reasons.
        if evidence_valid and not (
            provenance_info.get("partial_reasons")
            or static_data.get("unmapped_test_changes")
        ):

            try:

                path_tests, path_report = collect_path_fallback(
                    m4_data,
                    path_map_file,
                    head_inventory,
                    provenance_info,
                )

            except (
                FileNotFoundError,
                ValueError,
            ) as error:

                print(
                    "Path-Based fallback unavailable:",
                    error,
                )

        if path_report and path_report["sufficient"]:

            fallback_tier = "PATH_BASED"

            print(
                "Path-Based fallback tests:",
                len(path_tests),
            )

            selected_tests = merge_fallback_tests(
                selected_tests,
                path_tests,
            )

        else:

            fallback_tier = "FULL_TEST_SUITE"

            print(
                "Path-Based fallback is not sufficient."
            )

            full_tests = collect_full_test_suite(
                head_inventory
            )

            selected_tests = merge_fallback_tests(
                selected_tests,
                full_tests,
            )

    # -----------------------------------------------------
    # Final inventory validation
    # -----------------------------------------------------

    if head_inventory:

        invalid_final_tests = sorted(
            item["test_id"]
            for item in selected_tests
            if item["test_id"] not in head_inventory
        )

        if invalid_final_tests:
            raise ValueError(
                "Final Hybrid selection contains tests outside "
                "Head Inventory:\n"
                + "\n".join(invalid_final_tests[:10])
            )

    # -----------------------------------------------------
    # Provenance output
    # -----------------------------------------------------

    provenance_output = None

    if provenance_info:

        provenance_output = {
            "snapshot_id": provenance_info["snapshot_id"],
            "snapshot_commit": provenance_info["snapshot_commit"],
            "docker_image_digest": (
                provenance_info["docker_image_digest"]
            ),
            "production_scope": provenance_info["production_scope"],
            "base_inventory": provenance_info["base_inventory"],
            "head_inventory": provenance_info["head_inventory"],
            "file_level_fallback": (
                provenance_info["file_level_fallback"]
            ),
            "full_suite_fallback": (
                provenance_info["full_suite_fallback"]
            ),
            "mandatory_fallback": (
                provenance_info["mandatory_fallback"]
            ),
            "new_tests_at_head": (
                provenance_info["new_tests_at_head"]
            ),
            "partial_reasons": (
                provenance_info["partial_reasons"]
            ),
            "counts_by_reason": (
                provenance_info["counts_by_reason"]
            ),
        }

    # -----------------------------------------------------
    # Final report
    # -----------------------------------------------------

    provenance_data = provenance_source["data"] or {}

    base_commit = (
        m4_data.get("base_commit")
        or static_data.get("base_commit")
        or provenance_data.get("base_commit")
    )

    head_commit = (
        requested_head
        or m4_data.get("head_commit")
        or static_data.get("head_commit")
        or provenance_data.get("head_commit")
    )

    analysis_seconds = (
        time.perf_counter() - start_time
    )

    per_test_reason_code = {
        item["test_id"]: item.get("reason_codes", [])
        for item in selected_tests
    }

    per_test_sources = {
        item["test_id"]: item.get("selection_sources", [])
        for item in selected_tests
    }

    result = {
        "base_commit": base_commit,
        "head_commit": head_commit,

        "schema_version": SCHEMA_VERSION,
        "repository": "psf/black",
        "arm_id": arm,
        "selection_strategy": "HYBRID" if use_static else "COVERAGE_ONLY",

        "evidence_valid": evidence_valid,
        # Backward-compatible legacy field: this refers only to the
        # arm-level selection fallback (B/D), not execution safety expansion.
        "fallback_flag": fallback_used,
        "selection_fallback_flag": fallback_used,
        "fallback_flag_scope": "SELECTION_ONLY",
        "fallback_tier": fallback_tier,
        "fallback_reason": fallback_reason,

        "analysis_seconds": round(
            analysis_seconds,
            6,
        ),

        "analysis_completeness": completeness["status"],
        "completeness_reason": completeness["reason"],
        "completeness_reasons": completeness["reasons"],

        "m4_tests_count": len(m4_tests),
        "static_tests_count": len(static_tests),
        "selected_tests_count": len(selected_tests),

        "inventory_validation": {
            "validated": bool(
                evidence_valid and provenance_info
            ),
            "validation_method": "COUNT_AND_SHA256",
            "hash_verified": inventory_verified,
            "head_inventory_count": (
                len(head_inventory)
                if head_inventory
                else 0
            ),
            "head_inventory_sha256": (
                inventory_sha256(head_inventory) if head_inventory else None
            ),
        },

        "m4_provenance": provenance_output,

        "per_test_reason_code": per_test_reason_code,
        "per_test_selection_sources": per_test_sources,

        "selected_tests": selected_tests,

        # Static tests rejected by Head Inventory validation.
        "rejected_static_tests": rejected_static_tests,
        "rejected_static_tests_count": len(
            rejected_static_tests
        ),
    }

    # -----------------------------------------------------
    # Union accounting, decisions and execution safety
    # -----------------------------------------------------

    union = set(m4_tests) | set(static_tests)
    full_suite = bool(head_inventory) and (
        len(selected_tests) == len(head_inventory)
    )

    result["counts"] = {
        "m4": len(m4_tests),
        "static": len(static_tests),
        "overlap": len(set(m4_tests) & set(static_tests)),
        "union": len(union),
        "path_fallback_additions": sum(
            item["selection_sources"] == ["PATH_FALLBACK"]
            for item in selected_tests
        ),
        "full_suite_additions": sum(
            item["selection_sources"] == ["FULL_SUITE_FALLBACK"]
            for item in selected_tests
        ),
        "selected": len(selected_tests),
    }

    decisions = build_decisions(
        head_inventory,
        selected_tests,
        completeness["status"],
        fallback_tier,
    )

    if use_fallback and full_suite:
        # An inventory without a matching hash may miss tests.
        selection_class, safe = "FULL_SUITE", inventory_verified
    elif not use_fallback:
        selection_class, safe = "EXPERIMENTAL_CANDIDATE", False
    elif completeness["status"] == "complete" and not fallback_used:
        selection_class, safe = "COMPLETE_VALIDATED", True
    else:
        selection_class, safe = "PARTIAL_HEURISTIC_FALLBACK", False

    result.update({
        "selection_class": selection_class,
        "execution_safe": safe,
        "component_status": {
            "m4": m4_data.get("selection_status") or "unavailable",
            "static": (
                (static_data.get("selection_status") or "unavailable")
                if use_static
                else "not_used"
            ),
        },
        "path_fallback": path_report,
        "decision_summary": {
            name: sum(item["decision"] == name for item in decisions)
            for name in ("RUN", "SKIP", "RUN_FALLBACK")
        },
        "decisions": decisions,
    })

    # -----------------------------------------------------
    # Execution handoff
    # -----------------------------------------------------

    candidates = [item["test_id"] for item in selected_tests]
    exec_inventory, exec_verified = head_inventory, inventory_verified

    # Arms without fallback did not need an inventory for their candidates,
    # but the execution handoff does.
    if not exec_inventory:
        exec_inventory, exec_verified = load_fallback_inventory(
            head_commit, provenance_source["data"],
            inventory_dir, inventory_file,
        )

    action, execution_ids, action_reasons = plan_execution(
        incomplete_policy, safe, candidates,
        exec_inventory, exec_verified, execution_blocker,
    )

    # Fail closed if the handoff plan and its source lists disagree.
    candidate_id_set = set(candidates)
    execution_id_set = set(execution_ids)
    inventory_id_set = set(exec_inventory)

    if len(candidates) != len(candidate_id_set):
        raise ValueError("Candidate selection contains duplicate test IDs.")

    if action == "REFUSE" and execution_ids:
        raise ValueError("REFUSE action must not contain execution test IDs.")

    if action == "DISPATCH_SELECTION" and execution_id_set != candidate_id_set:
        raise ValueError(
            "Execution IDs do not exactly match the candidate selection."
        )

    if action == "DISPATCH_FULL_SUITE" and execution_id_set != inventory_id_set:
        raise ValueError(
            "Full-suite execution IDs do not exactly match the Head Inventory."
        )

    if action not in {"REFUSE", "DISPATCH_SELECTION", "DISPATCH_FULL_SUITE"}:
        raise ValueError(f"Unknown execution action: {action}")

    if static_failure:
        action_reasons.append(static_failure)

    reconciliation = {
        "head_commit": head_commit,
        "head_inventory_count": len(exec_inventory),
        "head_inventory_sha256": (
            inventory_sha256(exec_inventory) if exec_inventory else None
        ),
        "candidate": reconcile_ids(candidates, exec_inventory),
        "execution": reconcile_ids(execution_ids, exec_inventory),
        "rejected_static_tests": rejected_static_tests,
        "pytest_collect_only": "NOT_RUN_BY_SELECTOR",
    }

    expanded_to_full_suite = (
        action == "DISPATCH_FULL_SUITE"
        and set(execution_ids) == set(exec_inventory)
        and set(candidates) != set(exec_inventory)
    )
    if expanded_to_full_suite:
        action_reasons = list(dict.fromkeys(
            action_reasons + ["INCOMPLETE_SELECTION_EXPANDED_TO_FULL_SUITE"]
        ))

    # Keep the research/candidate decision separate from what M2 will execute.
    # The public `decision` now describes the actual execution handoff.
    for decision in decisions:
        candidate_decision = decision["decision"]
        decision["candidate_decision"] = candidate_decision
        test_id = decision["test_id"]
        if action == "REFUSE":
            decision["decision"] = "SKIP"
            decision["reason_codes"] = list(dict.fromkeys(
                decision["reason_codes"] + ["EXECUTION_REFUSED"]
            ))
        elif test_id in set(execution_ids):
            if test_id not in set(candidates):
                decision["decision"] = "RUN_FALLBACK"
                decision["evidence_sources"] = ["FALLBACK"]
                decision["reason_codes"] = list(dict.fromkeys(
                    decision["reason_codes"] + ["FULL_SUITE_FALLBACK"]
                ))
                decision["fallback_tier"] = "FULL_TEST_SUITE"
        else:
            decision["decision"] = "SKIP"

        # True when selection or execution fallback picked this test.
        decision["fallback_flag"] = "RUN_FALLBACK" in (
            candidate_decision, decision["decision"]
        )

    decision_summary = {
        name: sum(item["decision"] == name for item in decisions)
        for name in ("RUN", "SKIP", "RUN_FALLBACK")
    }
    result["decision_summary"] = decision_summary
    result["execution_tests_count"] = len(execution_ids)
    result["candidate_tests_count"] = len(candidates)
    # selected_tests_count and selected_tests remain the research/candidate
    # selection for backward compatibility; execution is reported separately.
    result["selected_tests_scope"] = "CANDIDATE_SELECTION"
    result["execution_fallback_flag"] = action == "DISPATCH_FULL_SUITE"
    result["execution_fallback_reason"] = (
        "INCOMPLETE_SELECTION_EXPANDED_TO_FULL_SUITE"
        if expanded_to_full_suite else (
            "SELECTED_CANDIDATES_EQUAL_HEAD_INVENTORY"
            if action == "DISPATCH_FULL_SUITE" else None
        )
    )
    result["execution"] = {
        "action": action,
        "reason_codes": action_reasons,
        "incomplete_policy": incomplete_policy,
        "test_count": len(execution_ids),
        "expanded_to_full_suite": expanded_to_full_suite,
        "fallback_applied": action == "DISPATCH_FULL_SUITE",
        "fallback_reason": (
            "INCOMPLETE_SELECTION_EXPANDED_TO_FULL_SUITE"
            if expanded_to_full_suite else (
                "SELECTED_CANDIDATES_EQUAL_HEAD_INVENTORY"
                if action == "DISPATCH_FULL_SUITE" else None
            )
        ),
        "ids_file": "selected_ids.txt" if execution_ids else None,
        "ids_sha256": (
            inventory_sha256(execution_ids) if execution_ids else None
        ),
    }
    result["status"] = "REFUSED" if action == "REFUSE" else "OK"

    # candidate_ids.txt is the research selection and is never for dispatch.
    # selected_ids.txt exists only when something may safely be run.
    write_ids(output_dir / "candidate_ids.txt", candidates)

    if execution_ids:
        write_ids(output_dir / "selected_ids.txt", execution_ids)

    (output_dir / "id_reconciliation.json").write_text(
        json.dumps(reconciliation, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    output_file = output_dir / "hybrid_results.json"

    with open(
        output_file,
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False,
        )

    # -----------------------------------------------------
    # Console summary
    # -----------------------------------------------------

    print("\n" + "=" * 60)
    print("SELECTION COMPLETED")
    print("=" * 60)

    print("Arm:", arm)
    print("Evidence valid:", evidence_valid)
    print("M4 tests:", len(m4_tests))
    print("Static tests:", len(static_tests))
    print("Rejected Static tests:", len(rejected_static_tests))
    print("Final selected tests:", len(selected_tests))
    print("Fallback:", fallback_used)
    print("Fallback tier:", fallback_tier)
    print("Completeness:", completeness["status"])

    print(
        "Inventory validated:",
        result["inventory_validation"]["validated"],
    )

    print("Selection class:", selection_class)
    print("Execution safe:", safe)
    print("Execution action:", action, f"({len(execution_ids)} IDs)")
    print("Analysis seconds:", round(analysis_seconds, 6))
    print("Output:", output_file)

    return result


# =========================================================
# 16. CLI
# =========================================================

def main():

    parser = argparse.ArgumentParser(
        description="Hybrid Test Selection Engine"
    )

    parser.add_argument(
        "--arm",
        choices=sorted(ARMS),
        default="C",
        help="A/B = coverage only, C/D = hybrid; B and D use fallback",
    )

    parser.add_argument(
        "--m4-file",
        required=True,
        help="Path to the M4 result JSON for the selected fix.",
    )

    parser.add_argument(
        "--provenance-file",
        default=None,
        help=(
            "M4 provenance JSON. If omitted, inferred from "
            "the M4 result filename."
        ),
    )

    parser.add_argument(
        "--static-file",
        default=str(DEFAULT_STATIC_FILE),
    )

    parser.add_argument(
        "--inventory-dir",
        default=str(DEFAULT_INVENTORY_DIR),
    )

    parser.add_argument(
        "--inventory-file",
        default=None,
        help="Optional explicit Head Inventory file.",
    )

    parser.add_argument(
        "--path-map-file",
        default=str(DEFAULT_PATH_MAP_FILE),
    )

    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
    )

    parser.add_argument(
        "--head-commit",
        default=None,
        help="Requested head SHA; needed when M4 evidence is missing.",
    )

    parser.add_argument(
        "--base-commit",
        default=None,
        help="Requested base SHA; evidence for another base is rejected.",
    )

    parser.add_argument(
        "--incomplete-policy",
        choices=INCOMPLETE_POLICIES,
        default="full-suite",
        help="What to dispatch when a selection is not execution safe.",
    )

    parser.add_argument(
        "--static-failure",
        default=None,
        help="Reason code when static analysis did not finish.",
    )

    args = parser.parse_args()

    result = run_hybrid(
        arm=args.arm,
        m4_file=args.m4_file,
        static_file=args.static_file,
        output_dir=args.output_dir,
        path_map_file=args.path_map_file,
        provenance_file=args.provenance_file,
        inventory_dir=args.inventory_dir,
        inventory_file=args.inventory_file,
        head_commit=args.head_commit,
        base_commit=args.base_commit,
        incomplete_policy=args.incomplete_policy,
        static_failure=args.static_failure,
    )

    if result["execution"]["action"] == "REFUSE":
        print("Dispatch refused: run nothing from this result.")
        sys.exit(EXIT_REFUSED)


if __name__ == "__main__":

    try:
        main()

    except (
        RuntimeError,
        ValueError,
        OSError,
    ) as error:

        print("\n" + "=" * 60)
        print("HYBRID SELECTION ENGINE FAILED")
        print("=" * 60)
        print(error)

        sys.exit(1)
