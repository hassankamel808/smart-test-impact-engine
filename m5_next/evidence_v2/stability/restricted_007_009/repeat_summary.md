# Repeated-run classification (M2 canonical reference, runs 007-009 (restricted))

- Generated 2026-12-23T19:54:29+00:00 by unstable_tests.py 1.0.0
- Command: `python unstable_tests.py classify --records C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-007\attempt_records.jsonl C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-008\attempt_records.jsonl C:\Users\iTECH\stie-m5-upload\m2-execution\artifacts\run-009\attempt_records.jsonl --out C:\Users\iTECH\stie-m5-upload\m5_next\evidence_v2\stability\restricted_007_009 --label M2 canonical reference, runs 007-009 (restricted)`
- Runs: 3 (attempt_records.jsonl, attempt_records.jsonl, attempt_records.jsonl)
- Tests seen: **796**

| class | tests |
|---|---|
| consistently_passing | 793 |
| consistently_skipped | 3 |

Skip reasons (consistently skipped):

- 2 x Marked with disabled optional tests (no_jupyter)
- 1 x Windows process pool worker limit

Unstable tests: **0**; infrastructure failures: **0**; incomplete or missing: **0**.
A test missing from some runs is `incomplete_or_missing`; it is never counted as a pass.
