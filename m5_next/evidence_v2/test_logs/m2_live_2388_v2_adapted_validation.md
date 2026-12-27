# Attempt-record validation report

- Generated: 2026-12-27T14:19:18+00:00
- Contract: `attempt.v2.schema.json` ($id https://stie.example/contracts/attempt/2.0.0, sha256 375cccb1101e9fee...)
- Command: `python validate_records.py --schema C:\Users\iTECH\stie-m5-upload\m5_next\contracts\attempt.v2.schema.json --records C:\Users\iTECH\.gemini\antigravity\brain\166dccf3-02b8-4f46-8b44-8a4c88bc9c83\scratch\m2_restricted_v2.jsonl --out C:\Users\iTECH\stie-m5-upload\m5_next\evidence_v2\test_logs\m2_live_2388_v2_adapted_validation.md`
- Input files (sha256, first 16 characters):
  - `C:\Users\iTECH\.gemini\antigravity\brain\166dccf3-02b8-4f46-8b44-8a4c88bc9c83\scratch\m2_restricted_v2.jsonl` 44e7a6caa12209bb

## Result

- Records read: **2388**; valid against the schema: **2388**; invalid: **0**
- `schema_version` values claimed in the records: {'2.0.0': 2388} (a claimed version is not evidence of compliance)
- Outcomes: {'passed': 2379, 'skipped': 9}

## Collection checks (retry chains, repeat groups, duplicate ids)

- Errors: **0**; warnings: **0**

## Reading this report

- An invalid record is not changed or dropped. If it cannot be represented, record the incompatibility and resolve the contract explicitly (new contract version or an x_ extension).
- `repeat_missing` warnings mean an attempt is absent; absent attempts are never counted as passes.
