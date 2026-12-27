# Attempt-record validation report

- Generated: 2026-12-27T14:19:04+00:00
- Contract: `attempt.v1.schema.json` ($id https://stie.example/contracts/attempt/1.0.0, sha256 a77eeabba9c42020...)
- Command: `python validate_records.py --schema C:\Users\iTECH\stie-m5-upload\m5_next\contracts\attempt.v1.schema.json --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-001\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-002\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-003\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-004\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-005\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-006\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-007\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-008\attempt_records.jsonl --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-009\attempt_records.jsonl --out C:\Users\iTECH\stie-m5-upload\m5_next\evidence_v2\test_logs\m2_live_7164_v1_validation.md`
- Input files (sha256, first 16 characters):
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-001\attempt_records.jsonl` 0f304ff2ea447933
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-002\attempt_records.jsonl` 225d3eed6c28e07e
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-003\attempt_records.jsonl` f5998c27727cae82
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-004\attempt_records.jsonl` 52091fdc5e7fa3c5
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-005\attempt_records.jsonl` 2fad07390c89d8ef
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-006\attempt_records.jsonl` c5eda7e4e30b313e
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-007\attempt_records.jsonl` 94e894ba7357a77d
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-008\attempt_records.jsonl` 6119089ab5b0f7a8
  - `C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-009\attempt_records.jsonl` 4b90305162b953f7

## Result

- Records read: **7164**; valid against the schema: **7164**; invalid: **0**
- `schema_version` values claimed in the records: {'1.0.0': 7164} (a claimed version is not evidence of compliance)
- Outcomes: {'passed': 7137, 'skipped': 27}

## Collection checks (retry chains, repeat groups, duplicate ids)

- Errors: **0**; warnings: **0**

## Reading this report

- An invalid record is not changed or dropped. If it cannot be represented, record the incompatibility and resolve the contract explicitly (new contract version or an x_ extension).
- `repeat_missing` warnings mean an attempt is absent; absent attempts are never counted as passes.
