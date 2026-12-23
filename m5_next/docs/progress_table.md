# M5 progress table (checkpoint — 2026-12-23)

Updated against `origin/m4-review-response` (`960ffec`), `origin/new_member_3` (`04211f1`), `origin/main` (`69c2bd8`), and `m5_next/evidence_v2/`. Full Steps 1–17 status: `m5_next/evidence_v2/STEPS_1_TO_17_STATUS.md`.

| # | Item | Status | Exact artifact (location) | Validation or experiment performed | Blocked by |
|---|---|---|---|---|---|
| 1 | Attempt contract (`v1.0.0`, `v2.0.0`, adapter) | In progress | `m5_next/contracts/`, `m5_next/evidence_v2/PRODUCER_CONSUMER_COMPATIBILITY_MATRIX.md` | `56/56` contract tests; M2 confirmed 6 points verbatim | Hassan (L-1), M3/M4, M1 |
| 2 | M2 record validation | Completed | `m5_submission_v1/A_contract/results/` | `7,164/7,164` valid against `v1.0.0`; `2,388/2,388` adapted valid against `v2.0.0` | - |
| 3 | Canonical stability (nine existing M2 runs) | Completed | `m5_next/evidence_v2/stability/` | `793` passing, `3` skipped, `0` unstable (no M2 reruns); Windows `3.15.2` kept separate | Hassan (L-4) |
| 4 | BugsInPy pilot correction | Completed (supplementary) | `m5_next/evidence_v2/bugsinpy/` | Verified on real raw logs: `10/10` bugs, `10/11` valid triggers, `_black_version.py` workaround disclosed | - |
| 5 | Missing-footprint analysis | Completed (draft policy) | `m5_next/docs/missing_footprint_final.md` | Reconciled against canonical M4 snapshot (`788` mapped, `8` missing); `blackd` process pool confirmed | Hassan (L-6) |
| 6 | Production-scope recommendation | In progress | `m5_next/docs/production_scope_recommendation.md` | `pyproject.toml` + widened coverage run | Hassan (L-2) |
| 7 | Five-revision integration & Stage D | In progress | `m5_next/evidence_v2/stage_d_5rev/`, `stage_d_pilot_v11/` | M4 parent snapshots + M3 `20/20` reconciled; legacy `292+62=354` proven & quarantined | Hassan (snapshot approval, L-5), M2 oracle |
| 8 | Metric dictionary, calculator `v1.1.0` & protocol | Completed (draft thresholds) | `m5_next/metrics/` | `31/31` tests passed; added duration-weighted reduction, relative time saved, storage/DB/rerun/worker, duplicate detection, distinct `<error>`/`<failure>` | Hassan (L-10 thresholds) |
| 9 | Joint miss review | Not started | `m5_next/metrics/miss_taxonomy.md`, `miss_review_template.csv` | Taxonomy & template ready | M2 oracle + M3 fixes |
| 10 | M3 A–D 5×4 audit | Completed (fixes open) | `m5_next/evidence_v2/m3_audit/` | `20/20` match M4 snapshot/inventory; Arms A/B match M4; Arm C quarantined (`partial`, no fallback); Arm D `partial` + `PATH_BASED` | M3 (Step 9 fixes) |
| 11 | Common-test oracle replay | Spec done; execution blocked | `m5_next/evidence_v2/oracle_spec/` | Exact base/head SHAs + SHA-256 overlay manifest for all 5 fixes | Hassan (L-8), M2 (30 Docker runs) |
| 12 | Integrated A–D metrics, overhead & final report | Blocked / skeleton only | `m5_next/research/member-5-evaluation.md` | Windows `3.17×` collection overhead is non-canonical only; M4 Docker timings exist | Steps 6, 7, 9, 15 |
