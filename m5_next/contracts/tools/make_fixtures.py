"""Regenerates contracts/fixtures/{valid,invalid}. All fixtures are SYNTHETIC (notes say so)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "..", "fixtures")
HEAD = "0aa7ce6926f097d06e348edf89937d3f770b37f1"
BASE = "87e6d4c3" + "0" * 32


def base(**over):
    r = {"schema_version": "2.0.0", "attempt_id": "fx-ref-g1-i1-t001-a1", "attempt_number": 1, "previous_attempt_id": None,
         "repeat": {"group_id": "fx-ref-g1", "index": 1, "total": 3}, "scope": "test",
         "repository": {"name": "psf/black", "url": "https://github.com/psf/black"},
         "revision": {"base_sha": None, "head_sha": HEAD, "base_ref": None, "head_ref": None},
         "strategy": {"name": "reference_full", "mode": "full_suite", "arm": None, "fallback_enabled": None, "selector_version": None},
         "test_id": "tests/test_ranges.py::test_example", "outcome": "passed",
         "completeness": {"status": "complete", "reason": None, "phases_completed": ["setup", "call", "teardown"]},
         "timing": {"started_at": "2026-11-21T10:00:00Z", "duration_s": 0.12},
         "environment": {"os": "Linux", "os_version": "Ubuntu 24.04", "arch": "x86_64", "python": "3.12.3",
                         "tools": {"pytest": "9.2.0", "coverage": "7.17.3"}, "container_image": None, "image_digest": None,
                         "runner": "fixture", "workers": 1},
         "failure": None, "skip": None, "artifacts": [],
         "provenance": {"produced_by": {"tool": "make_fixtures.py", "version": "1.0.0", "command": None}, "input_refs": [],
                        "recorded_at": "2026-11-21T10:00:01Z"},
         "notes": "FIXTURE - synthetic record, not real evidence"}
    r.update(over)
    return r


def fail(cls, etype, sig, msg="boom"):
    return {"class": cls, "error_type": etype, "error_signature": sig, "message_excerpt": msg}


T0 = {"started_at": "2026-11-21T10:00:00Z", "duration_s": None}
valid = {
    "passed.json": base(),
    "failed_assertion.json": base(attempt_id="fx-fail-0001", outcome="failed", failure=fail("assertion", "AssertionError", "AssertionError@test_black.py:test_x", "1 != 0")),
    "failed_product_exception.json": base(attempt_id="fx-fail-0002", outcome="failed", failure=fail("product_exception", "KeyError", "KeyError@black.py:normalize_invisible_parens", "'x'")),
    "skipped_platform.json": base(attempt_id="fx-skip-0001", outcome="skipped", timing={"started_at": "2026-11-21T10:00:00Z", "duration_s": 0.0},
                                  skip={"reason": "Signal handlers aren't supported on Windows", "category": "platform"}),
    "infra_fixture_missing.json": base(attempt_id="fx-infra-0001", outcome="infrastructure_error",
                                       failure=fail("fixture_missing", "FileNotFoundError", "FileNotFoundError@tests/data/async_as_identifier.py", "No such file"),
                                       timing={"started_at": "2026-11-21T10:00:00Z", "duration_s": 0.01}),
    "infra_timeout.json": base(attempt_id="fx-infra-0002", outcome="infrastructure_error", failure=fail("timeout", None, "timeout@1800s", "killed after 1800 s"),
                               completeness={"status": "partial", "reason": "runner killed the process", "phases_completed": ["setup"]}, timing=dict(T0)),
    "partial_crash.json": base(attempt_id="fx-part-0001", outcome="partial",
                               completeness={"status": "partial", "reason": "worker crashed during the call phase", "phases_completed": ["setup"]}, timing=dict(T0)),
    "run_scope_collection_error.json": base(attempt_id="fx-run-0001", scope="run", test_id=None, outcome="infrastructure_error",
                                            failure=fail("environment_error", "ImportError", "ImportError@conftest.py:<module>", "collection failed"),
                                            timing=dict(T0), completeness={"status": "partial", "reason": "collection aborted before any test ran", "phases_completed": []}),
    "selected_run_arm_d.json": base(attempt_id="fx-armd-0001", revision={"base_sha": BASE[:40], "head_sha": HEAD, "base_ref": None, "head_ref": None},
                                    strategy={"name": "hybrid_with_fallback", "mode": "selected", "arm": "D", "fallback_enabled": True, "selector_version": "0.1.0"}),
    "extension_field.json": dict(base(attempt_id="fx-ext-0001"), x_m2_note="an extra field is allowed only with the x_ prefix"),
}
retry_sequence = [
    base(attempt_id="fx-retry-a1", outcome="failed", failure=fail("unknown", None, "unknown@flaky", "first try failed")),
    base(attempt_id="fx-retry-a2", attempt_number=2, previous_attempt_id="fx-retry-a1"),
]

invalid = {
    "missing_outcome.json": ({k: v for k, v in base().items() if k != "outcome"}, "outcome"),
    "failed_without_failure.json": (base(outcome="failed"), "failure"),
    "skipped_without_skip.json": (base(outcome="skipped"), "skip"),
    "passed_with_failure.json": (base(failure=fail("assertion", "AssertionError", "x@y:z")), "failure"),
    "bad_sha.json": (base(revision={"base_sha": None, "head_sha": "abc123", "base_ref": None, "head_ref": None}), "does not match"),
    "retry_without_previous.json": (base(attempt_number=2), "previous_attempt_id"),
    "partial_without_reason.json": (base(outcome="partial", completeness={"status": "partial", "reason": None}, timing=dict(T0)), "None"),
    "unprefixed_extra_field.json": (dict(base(), vendor_note="not allowed"), "vendor_note"),
    "failed_with_infra_class.json": (base(outcome="failed", failure=fail("timeout", None, "timeout@1s")), "timeout"),
    "infra_with_assertion_class.json": (base(outcome="infrastructure_error", failure=fail("assertion", "AssertionError", "a@b:c")), "assertion"),
    "negative_duration.json": (base(timing={"started_at": "2026-11-21T10:00:00Z", "duration_s": -1}), "minimum"),
    "wrong_schema_version.json": (base(schema_version="1.0.0"), "2.0.0"),
    "partial_status_with_passed_outcome.json": (base(completeness={"status": "partial", "reason": "x"}), "partial"),
    "test_scope_without_test_id.json": (base(test_id=None), "string"),
}


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    for d in ("valid", "invalid"):
        os.makedirs(os.path.join(FIX, d), exist_ok=True)
    for n, r in valid.items():
        dump(os.path.join(FIX, "valid", n), r)
    dump(os.path.join(FIX, "valid", "retry_sequence.json"), retry_sequence)
    expect = {}
    for n, (r, kw) in invalid.items():
        dump(os.path.join(FIX, "invalid", n), r)
        expect[n] = kw
    dump(os.path.join(FIX, "invalid", "EXPECT.json"), expect)
    print("fixtures written:", len(valid) + 1, "valid files,", len(invalid), "invalid files")
