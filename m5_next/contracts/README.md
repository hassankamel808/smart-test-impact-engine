# contracts/ - STIE attempt record contract

- `attempt.v1.schema.json` - **1.0.0**: formalization of the record M2's harness actually writes (checked against his nine runs, 7164 records).
- `attempt.v2.schema.json` - **2.0.0** (draft until the leader approves): the richer record for selector arms, retries, partial work.
- `adapters/m2_v1_to_v2.py` - converts M2's 1.0.0 records to 2.0.0 without touching the originals. `COMPATIBILITY.md` - the M2/M3/M4/M5 note.
- `fixtures/valid/`, `fixtures/invalid/` for 2.0.0 and `fixtures/v1/` for 1.0.0 (+ `EXPECT.json` with the reason each invalid fixture must fail). All fixtures are **synthetic**.
- `tests/test_attempt_contract.py` - run `python -m pytest contracts/tests -q` (needs `pytest`, `jsonschema`).
- `tools/validate_records.py` - validate real records and write a validation report. `tools/compare_schemas.py` - diff two schemas. `tools/make_fixtures.py` - regenerate fixtures.

## What a record is
One execution attempt of one test (`scope: test`), or of a run that produced no per-test result (`scope: run`, `test_id: null`).
Retries and repeats are **separate records** (`attempt_number`, `previous_attempt_id`, `repeat.group_id/index/total`); nothing is overwritten.

## Outcomes and what each requires
| outcome | requires |
|---|---|
| passed | complete; numeric duration; no failure; no skip |
| failed | `failure` with class `assertion`, `product_exception`, `test_exception` or `unknown` |
| skipped | `skip` with reason and category |
| infrastructure_error | `failure` with class `fixture_missing`, `import_error`, `dependency_error`, `environment_error`, `runner_infra`, `network`, `disk`, `oom`, `timeout` or `crash` |
| partial | `completeness.status = partial` with a reason |

Always present: repository, base/head SHA (base may be null), strategy name and mode (arm and fallback flag where applicable), test id, attempt id, environment (OS, Python, tool versions, image digest if any), timing, provenance.
Extra fields are only accepted with an `x_` prefix, so every deviation is explicit. `schema_version` alone proves nothing: `validate_records.py` also checks unique ids, intact retry chains and groups with missing repeats (a missing attempt is never a pass).

## Change policy
Any change to field names, enums or required fields needs a new version (`1.1.0` for compatible additions, `2.0.0` for breaking changes) and a compatibility note for M2, M3, M4 and M5.

## Compatibility note (to complete after M2's records are validated)
| Member | Produces / consumes | Status |
|---|---|---|
| M2 | reference-run attempt records (canonical evidence) | pending M2's schema and records |
| M3 | selector decisions per test (strategy.arm, reason codes in `x_` fields until agreed) | to agree |
| M4 | baseline selections and coverage snapshots (`input_refs`, `artifacts`) | to agree |
| M5 | consumes all of the above; owns the schema and the metric report | draft |
