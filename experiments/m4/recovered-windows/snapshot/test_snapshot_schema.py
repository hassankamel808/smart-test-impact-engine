
import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


SCHEMA_PATH = Path(__file__).resolve().parent / "coverage-snapshot-schema.json"

schema = json.loads(
    SCHEMA_PATH.read_text(encoding="utf-8")
)

validator = Draft202012Validator(
    schema,
    format_checker=FormatChecker(),
)

valid_manifest = {
    "schema_version": "2.0",
    "snapshot_id": "schema-test-001",
    "repository": "psf/black",
    "commit_sha": "0aa7ce6926f097d06e348edf89937d3f770b37f1",
    "created_at": "2026-11-26T18:00:00Z",
    "environment": {
        "operating_system": "Windows",
        "python_version": "3.13.6",
        "architecture": "AMD64",
        "docker_image": None,
        "docker_image_digest": None
    },
    "tools": {
        "pytest_version": "9.2.0",
        "coverage_version": "7.17.3",
        "pytest_cov_version": "7.1.0"
    },
    "test_configuration": {
        "scope": "regular (no_jupyter)",
        "collection_command": "python -m pytest tests --collect-only",
        "coverage_command": "python -m pytest tests --cov",
        "test_count": 4,
        "coverage_scope": "src/black",
        "worker_count": 1
    },
    "artifacts": {
        "raw_coverage": {
            "path": "artifacts/coverage.data",
            "sha256": "a" * 64
        },
        "coverage_matrix": {
            "path": "artifacts/coverage-matrix.csv",
            "sha256": "b" * 64
        },
        "per_test_mapping": {
            "path": "artifacts/per-test-mapping.csv",
            "sha256": "c" * 64
        },
        "test_inventory": {
            "path": "artifacts/test-inventory.txt",
            "sha256": "d" * 64
        }
    },
    "validity": {
        "status": "valid",
        "invalid_reason": None
    }
}


def check_test(name, manifest, should_pass):
    errors = list(validator.iter_errors(manifest))
    passed = len(errors) == 0

    if passed == should_pass:
        print(f"PASS: {name}")
        return True

    print(f"FAIL: {name}")

    for error in errors[:3]:
        print(f"  - {error.message}")

    if passed and not should_pass:
        print("  The invalid manifest was incorrectly accepted.")

    return False


def main():
    print("SNAPSHOT SCHEMA TESTS")
    print("=" * 45)

    Draft202012Validator.check_schema(schema)
    print("PASS: Schema follows Draft 2020-12.")

    results = []

    results.append(
        check_test(
            "Valid v2.0 manifest is accepted",
            copy.deepcopy(valid_manifest),
            True,
        )
    )

    test = copy.deepcopy(valid_manifest)
    del test["commit_sha"]

    results.append(
        check_test(
            "Missing required field is rejected",
            test,
            False,
        )
    )

    test = copy.deepcopy(valid_manifest)
    test["artifacts"]["raw_coverage"]["sha256"] = "invalid"

    results.append(
        check_test(
            "Invalid artifact checksum is rejected",
            test,
            False,
        )
    )

    test = copy.deepcopy(valid_manifest)
    test["schema_version"] = "1.0"

    results.append(
        check_test(
            "Unsupported schema version is rejected",
            test,
            False,
        )
    )

    test = copy.deepcopy(valid_manifest)
    test["unexpected_field"] = "not allowed"

    results.append(
        check_test(
            "Unknown top-level field is rejected",
            test,
            False,
        )
    )

    test = copy.deepcopy(valid_manifest)
    test["created_at"] = "not-a-date"

    results.append(
        check_test(
            "Invalid date-time is rejected",
            test,
            False,
        )
    )

    print("=" * 45)

    # Check consistency with the strict validator's Docker rule.
    test = copy.deepcopy(valid_manifest)
    test["environment"]["docker_image"] = "example/image:latest"
    test["environment"]["docker_image_digest"] = "not-a-valid-digest"

    docker_errors = list(validator.iter_errors(test))

    if not docker_errors:
        print(
            "ISSUE FOUND: Schema accepts an invalid Docker digest. "
            "We should tighten this rule."
        )
    else:
        print("PASS: Invalid Docker digest is rejected.")

    passed_count = sum(results)
    total_count = len(results)

    print(f"\nSchema tests passed: {passed_count}/{total_count}")

    if passed_count != total_count:
        raise SystemExit(1)

    print("BASIC SCHEMA TESTS PASSED")


if __name__ == "__main__":
    main()
