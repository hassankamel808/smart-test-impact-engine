# Member 5 - Evaluation and reliability (DRAFT skeleton with the evidence available so far)

Tags: [INPUT READY] evidence exists; [PENDING M2/M3/M4/LEADER] waiting on that person; [TO WRITE] text still to be written.
Nothing in this file is a final result. Numbers come from `m5_submission_v1/` and are qualified where stated.

## 1. Purpose and status
Evaluate test-selection arms A to D against the full-suite reference, with trustworthy ground truth, a shared data contract and a reviewed list of misses. [TO WRITE]

## 2. Metric dictionary and edge-case definitions [INPUT READY]
`metrics/metric_dictionary.md`, reference implementation `metrics/stie_metrics.py` (21 tests). N/A rules: zero denominator, missing labels, incomplete runs, skipped and infrastructure outcomes.

## 3. Data contracts
- Attempt record 1.0.0 (M2's reference runs) formalized as `attempt.v1.schema.json`; all 7164 records of nine runs validate. [INPUT READY]
- Attempt record 2.0.0 (selector arms, retries, partial work) as `attempt.v2.schema.json`; adapter `m2_v1_to_v2.py`; 56 contract tests. [INPUT READY]
- M2 confirmed the six points (`docs/coordination/M2_reply_verbatim.md`). Approval of the split: [PENDING LEADER].
- Metric-report contract: the calculator reads `stie-eval-input/1.0.0` and writes CSV plus `metrics_run.json`; a JSON Schema for the report is not written yet. [TO WRITE, if the leader wants one]

## 4. Experimental protocol and preregistration status
`metrics/experiment_protocol.md`. Not preregistered; thresholds [PENDING LEADER].

## 5. Canonical unstable-test list [INPUT READY]
M2's reference runs 007..009 and the nine-run supporting list: 793 consistently passing, 3 consistently skipped, 0 unstable. Windows (Python 3.15.2) versus canonical: 15 tests differ (14 skipped on Windows only, 1 skipped on Linux only). Keep the two sets separate.

## 6. Stage C/D labels and reference provenance
- Eleven fault-revealing pairs in eight changes, all in `tests/test_format.py`; footprints from the pinned commit, not the parents. Qualified pilot. [PENDING M4 for parent revisions]
- Stage D was computed by M5's own pilot scripts on Windows (M5's footprint, name-based path rule, import-closure static selector). It is not M4's baseline and not the A to D arms. M4's five-fix set overlaps in one revision (5666).
- Reconciliation against each case's own suite (572 to 784 tests). The 354-versus-292 difference for `d_42047e10` is explained by class-based IDs: the audit's 292 (coverage) and 328 (static) equal the counts of function-style IDs only; class-based IDs add 62 and 204. [PENDING LEADER to confirm the rule; then finalize recall]

## 7. BugsInPy pilot
Ten Black bugs, 11 trigger tests: 10 valid, 1 fixture error (bug 6). All depend on a documented `_black_version.py` workaround. Separate supplementary benchmark. [INPUT READY]

## 8. Shared revision and test inventory
M2's expected list, M4's canonical mapping and the Windows collected list agree on all 796 IDs. M4's five-fix revision set is checked (`G_m4_crosscheck/`); per-revision inventories [PENDING M4]; one agreed revision set [PENDING LEADER, L-7].

## 9. Per-arm metrics and selector comparisons
Arms A to D with C vs A, D vs B, B vs A, D vs C. [PENDING M3 and M4 selected IDs]

## 10. Miss taxonomy and joint review
`metrics/miss_taxonomy.md`, `metrics/miss_review_template.csv`. [PENDING M3 for the joint review]

## 11. Overhead and timing
M4 provides paired timings in the canonical image (`experiments/m4/overhead-evidence/`); not yet reviewed by M5 or compared with the Windows figure below. [PENDING review]
Local, Windows, Python 3.15.2: serial mean 156.2 s, coverage mean 494.5 s, ratio 3.17x. This is coverage-collection overhead only, not the hybrid selector's overhead, and not the canonical figure. Collection, export, analysis, selected execution and end-to-end time to be separated in the canonical environment. [PENDING M2, M4]

## 12. Risks, limitations and unresolved decisions
Label concentration (one test module); footprint provenance; 62 always-run tests (7.8%) and 4 unexplained tests; blackd runs black in a process pool; small sample; single machine; the unresolved decisions L-1 to L-5 in `coordination_log.md`.

## 13. Final recommendation
Research question: does static evidence plus fallback improve selection without losing fault-revealing tests? [TO WRITE after item 9]
Machine learning: recommend it only if the combined data holds enough trustworthy, time-ordered labels from independent changes. Current data (11 pairs from 8 changes in one test module, plus 10 BugsInPy trigger labels from a separate benchmark) is unlikely to be sufficient; a documented no-ML recommendation is acceptable. [TO WRITE with the final counts]
