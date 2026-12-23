# Member 5 - Evaluation and reliability (DRAFT skeleton synced to 2026-12-23 evidence)

Tags: `[INPUT READY]` verified evidence exists; `[PENDING M2/M3/M4/LEADER]` waiting on that person; `[TO WRITE]` final synthesis text still to be written.
Nothing in this file is a final integrated A–D result. All numbers trace to `m5_next/evidence_v2/` and `m5_submission_v1/`.

## 1. Purpose and status
Evaluate test-selection arms A to D and M4 baselines against the canonical full-suite reference, with trustworthy ground truth, a shared data contract, and a jointly reviewed list of misses. `[TO WRITE]`

## 2. Metric dictionary and edge-case definitions `[INPUT READY]`
`m5_next/metrics/metric_dictionary.md` (`v1.1.0`), reference implementation `m5_next/metrics/stie_metrics.py` (`v1.1.0`, **31 passing tests**). Covers test reduction, duration-weighted reduction, test-level & change-level recall, separately reported selected-run and end-to-end speedup & relative time saved, overhead (collection, export, analysis, storage/DB size, rerun cost, worker-seconds), fallback rate, explicit duplicate-ID reporting (`--strict-duplicates`), distinct JUnit `<error>` vs `<failure>`, and N/A rules.

## 3. Data contracts
- Attempt record `1.0.0` (M2's reference runs) formalized as `attempt.v1.schema.json`; all `7,164/7,164` records of nine runs validate. `[INPUT READY]`
- Attempt record `2.0.0` (selector arms, retries, partial work) as `attempt.v2.schema.json`; adapter `m2_v1_to_v2.py`; **56 passing contract tests**. `[INPUT READY]`
- Producer/consumer compatibility matrix: `m5_next/evidence_v2/PRODUCER_CONSUMER_COMPATIBILITY_MATRIX.md`. M2 confirmed the six points (`docs/coordination/M2_reply_verbatim.md`). Formal approval of the `v1/v2` split: `[PENDING LEADER, L-1]`. M3/M4 selector contract acceptance and M1 consumer assignment: `[PENDING M3, M4, M1]`.

## 4. Experimental protocol and preregistration status
`m5_next/metrics/experiment_protocol.md`. Common-test oracle replay spec & overlay manifest: `m5_next/evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md`. Not preregistered yet; thresholds `[PENDING LEADER, L-10]`.

## 5. Canonical unstable-test list `[INPUT READY]`
M2's canonical Docker reference runs `007..009` (restricted) and the full nine-run set (`m5_next/evidence_v2/stability/`, no M2 reruns): **793 consistently passing, 3 consistently skipped, 0 unstable** (in the 9-run sample; rare flakiness is not ruled out). Older Windows/Python 3.15.2 runs (`780` passed, `16` skipped) differ on 15 tests (`14` skipped on Windows only, `1` skipped on Linux only) and are kept strictly separate as supplementary pilot data. Canonical environment approval: `[PENDING LEADER, L-4]`.

## 6. Five-revision integration, oracle labels, and legacy Stage D pilot
- **Five-revision working set (`m5_next/evidence_v2/stage_d_5rev/`):** M4 supplied parent-revision Docker snapshots, per-revision parent/head inventories, head full-suite runs, and path/Coverage.py/dynamic/testmon selections (`origin/m4-review-response` @ `960ffec`). Formal snapshot approval: `[PENDING LEADER]`.
- **Canonical common-test oracle labels (`P0.1`):** Specified in `m5_next/evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md` (3 overlay + 3 fixed-head runs per fix in M2's restricted Docker runner). Execution: `[PENDING LEADER L-8, M2 execution]`.
- **Legacy M5 Windows Stage D pilot (quarantined, supplementary only):** 11 one-replay Windows labels across 8 changes (all in `tests/test_format.py`, pinned-commit coverage, only `fix-5666` overlaps M4's five fixes). Not canonical oracle ground truth. On `v1.1.0` metrics, coverage median test reduction is `39.55%` but duration-weighted reduction is `17.18%` (`1.21x` estimated selected-run speedup). The `d_42047e10` `292`-vs-`354` gap is explained by function-style-only (`292`) vs exact including class-based IDs (`+62 = 354`; static `328 + 204 = 532`). `[PENDING LEADER L-5]`.

## 7. BugsInPy pilot `[INPUT READY — SUPPLEMENTARY]`
Verified on real raw logs (`m5_next/evidence_v2/bugsinpy/`): 10 Black bugs, 11 trigger tests — **10 valid reproductions, 1 fixture error** (bug 6 `test_async_as_identifier`; `test_python37` is valid). All 10 depend on the disclosed `_black_version.py` workaround on older Black / Python 3.8.3. Kept separate from canonical Stage D labels.

## 8. Shared revision and test inventory `[INPUT READY — APPROVAL PENDING]`
At the pinned commit `0aa7ce69...`, M2's expected list, M4's canonical mapping, and M5's Windows collected list agree identically on all `796` node IDs. M4 supplied per-revision parent/head inventories for all 5 fixes (`781..796` tests); M3's 20 outputs match all 5 head inventories with `0` outside-inventory IDs. Runner-level confirmation: `[PENDING M2 Step 8]`.

## 9. Per-arm metrics and selector comparisons `[AUDITED; EXECUTION & LABELS PENDING]`
M3 delivered all 20 A–D outputs (`origin/new_member_3` @ `04211f1`), audited read-only in `m5_next/evidence_v2/m3_audit/m3_5x4_audit_report.md`:
- Arms A & B match M4 dynamic selections identically (`253`, `542`, `38`, `110`, `284`).
- **Arm C is quarantined** (`analysis_completeness: "partial"`, no fallback, `execution_safe: false`).
- Arm D triggers `PATH_BASED` fallback on all 5 fixes (`partial`, `execution_safe: false`).
- Open M3 fixes: per-test `fallback_flag`, `execution_safe` explanation, `selection_strategy` on Arms A/B, CRLF normalization on copied inventory `.txt` files. Final paired A–D metrics await M2 oracle labels and M2 selected-run execution. `[PENDING M2, M3]`

## 10. Miss taxonomy and joint review
`m5_next/metrics/miss_taxonomy.md`, `miss_review_template.csv`, `miss_evidence_pack.py`. Review starts once validated oracle labels and finalized M3 selections exist. `[PENDING M2, M3]`

## 11. Overhead and timing
M4 provides canonical Docker paired timings (`experiments/m4/overhead-evidence/`); reconciliation with M5 overhead columns `[PENDING M4/M2]`. Local Windows/Python 3.15.2 coverage-collection ratio (`3.17x`, serial mean `156.2 s` vs coverage mean `494.5 s`) is non-canonical collection overhead only and must not be reported as hybrid selector overhead.

## 12. Risks, limitations and unresolved decisions
- **Missing footprints (canonical M4 snapshot):** `788/796` mapped, `8` unmapped (the earlier Windows `62 always-run` proposal is withdrawn; the 4 Windows R4 tests are explained on Linux). However, `38/44` `blackd` tests map only to `src/blackd` because `blackd` formats via `ProcessPoolExecutor` — open policy decision `[PENDING LEADER, L-6]`.
- Other limits: small sample (`5` fixes), synthetic reverse-fix/overlay oracle, Arm C `partial` static status, BugsInPy `_black_version.py` workaround, 9-run stability sample size. Open decisions `L-1..L-10` tracked in `m5_next/docs/coordination_log.md`.

## 13. Final recommendation
`[TO WRITE after Step 16 main integrated A–D evaluation]`
Machine learning remains unrecommended unless sufficient independent, time-ordered, non-synthetic labels exist.
