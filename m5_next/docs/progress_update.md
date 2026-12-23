# M5 progress update (status per leader review)

Updated: 2026-12-23 UTC on `m5-evidence` (local `m5_next/evidence_v2/`). Canonical environment is M2's pinned Docker image (`sha256:97ad1d4c...`, Linux, Python 3.12.16, pytest 9.2.0, **793 passed / 3 skipped / 796 total**). Older Windows/Python 3.15.2 runs (**780 passed / 16 skipped / 796 total**) are kept separate as supplementary pilot evidence and never mixed into canonical counts.

| # | Item | Status | Artifact | Depends on |
|---|---|---|---|---|
| 1 | Shared attempt schema + M2 validation | **Completed (approval pending)** | `contracts/` (`v1.0.0`/`v2.0.0`, adapter, `56/56` tests), `evidence_v2/PRODUCER_CONSUMER_COMPATIBILITY_MATRIX.md` | **Hassan** (L-1), **M3/M4**, **M1** |
| 2 | BugsInPy correction | **Completed (verified from raw logs)** | `evidence_v2/bugsinpy/` (`10/10` bugs, `10/11` valid triggers, bug 6 `test_async_as_identifier` = `fixture_error`, `_black_version.py` workaround disclosed) | Supplementary only (Python 3.8.3) |
| 3 | Canonical unstable-test list from M2 | **Completed (no M2 reruns)** | `evidence_v2/stability/all9/` & `restricted_007_009/` (`793` pass, `3` skip, `0` unstable in 9 runs) | **Hassan** (L-4) |
| 4 | Missing-footprint + production scope | **Completed (draft policy; approval open)** | `docs/missing_footprint_final.md`, `docs/production_scope_recommendation.md` | **Hassan** (L-2, L-6) |
| 5 | Five-revision integration & legacy Stage D | **In progress** | `evidence_v2/stage_d_5rev/`, `evidence_v2/stage_d_pilot_v11/` (`292+62=354` proof; legacy pilot quarantined) | **Hassan** snapshot approval & L-5; **M2** oracle labels |
| 6 | M3 A–D 5×4 audit | **Completed (handoff fixes open)** | `evidence_v2/m3_audit/m3_5x4_completeness_matrix.{csv,json}`, `m3_5x4_audit_report.md` | **M3** (per-test `fallback_flag`, `execution_safe`, Arm C quarantine, CRLF) |
| 7 | D4 metric dictionary & calculator `v1.1.0` | **Completed** | `metrics/stie_metrics.py`, `metrics/metric_dictionary.md`, `stage_d_to_eval_input.py`, `stage_d_reconcile.py` (`31/31` tests) | - |
| 8 | Common-test oracle replay | **Spec done; execution blocked** | `evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md`, `oracle_overlay_manifest.json` | **Hassan** (L-8), **M2** (30 restricted Docker runs) |
| 9 | Integrated A–D evaluation & metrics | **Blocked** | Calculator `v1.1.0` ready | Steps 6, 7, 9, 15 (**M2, M3, M4, Hassan**) |
| 10 | Joint miss review with M3 | **Not started** | Taxonomy, template & evidence-pack ready (`metrics/`) | Oracle labels + M3 fixes |
| 11 | Overhead analysis & final report | **Skeleton only** | `research/member-5-evaluation.md` (local Windows `3.17×` kept separate from canonical Docker timings) | Items 8–10 + M4 Docker timings |
