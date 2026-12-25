# M5 Steps 1–17 Integration Status Matrix

Generated: 2026-12-23 UTC | Branch: `m5-evidence` (base `496a9e59048807db902d9146779ff41b04e3603e`, local updates uncommitted)
Other branch SHAs verified:
- `origin/main` (M2 PR #6): `69c2bd8`
- `origin/member-2-experiment-import`: `508cdd0`
- `origin/m4-review-response`: `1bbf2cc` (frozen per M4 2026-12-24 confirmation)
- `origin/m3_update`: `38ae5d6` (supersedes `origin/new_member_3` @ `04211f1` and `63e828c`)
- Canonical Black baseline: `0aa7ce6926f097d06e348edf89937d3f770b37f1`
- Canonical Docker image digest: `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef`

| Step | Task | Status | Responsible / Blocked By | Proof & Artifact Path |
|---:|---|---|---|---|
| 1 | Freeze integration evidence baseline | **DONE WITH PROOF** | M5 solo | `m5_next/evidence_v2/integration_baseline_manifest.json` (all branch SHAs, image digest, schemas, tool versions, 27 hashed outputs) |
| 2 | Register five M4 parent/fix inputs as working baseline | **IN PROGRESS** | M4 (Aly Tamer) confirmed frozen (`1bbf2cc`, opening PR); **Hassan** formal snapshot approval pending | `m5_next/evidence_v2/stage_d_5rev/five_revision_reconciliation.{csv,json}`; `docs/coordination/M4_reply_verbatim.md` |
| 3 | Reconcile delivered M3 A–D outputs (5×4 matrix) | **DONE WITH PROOF** (audit complete; fixes/sign-off open in Step 9) | M5 + M3 (Kirolles Reda) | `m5_next/evidence_v2/m3_audit/m3_5x4_completeness_matrix.{csv,json}`, `m3_5x4_audit_report.md` (20/20 verified; Arm C quarantined, missing per-test `fallback_flag` flagged) |
| 4 | Finalize shared evaluation-input contract | **BLOCKED** | **Hassan** (L-1 v1/v2 split), **M3/M4** (selector field acceptance), **M1** (future consumer) | `m5_next/contracts/` (56/56 contract tests pass), `m5_next/evidence_v2/PRODUCER_CONSUMER_COMPATIBILITY_MATRIX.md` |
| 5 | Write common-test oracle replay specification | **DONE WITH PROOF** (awaiting approval) | M5 solo; **Hassan** (L-8) approval pending | `m5_next/evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md`, `oracle_overlay_manifest.json` (exact SHAs + SHA-256 of every overlaid `tests/` file) |
| 6 | Execute oracle replay in canonical Docker (3 overlay + 3 head per fix) | **BLOCKED** | **M2 (Mohamed Gamal)** (Docker execution); M4 revision inputs ready; Hassan L-8 approval | Spec handed off (`ORACLE_REPLAY_SPEC.md`); 0/30 canonical oracle runs executed so far |
| 7 | Validate oracle results & build fault-revealing pair ledger | **BLOCKED** | Blocked on Step 6 (**M2**) | Cannot label without canonical 3+3 replay evidence; 11 Windows pilot labels explicitly excluded |
| 8 | Verify current-head pytest node-ID mapping & inventory compatibility | **IN PROGRESS** | M5 done statically; **M2** runner confirmation pending | All 20 M3 files match M4 head inventory count & canonical SHA (`m3_5x4_audit_report.md`); M2 runner check pending |
| 9 | Close per-test A–D handoff gaps (Arm C, `fallback_flag`, `execution_safe`) | **IN PROGRESS** | **M3 (Kirolles Reda)** — per-test `fallback_flag` & `COVERAGE_ONLY` **FIXED** in `38ae5d6`; repo cleanup (`m2-execution/` restored, zips/pyc removed), CRLF, & Arm C/D policy confirmation open | `m3_audit/m3_update_38ae5d6_audit.md` (0 per-test field issues across 20/20 files; Arms C & D quarantined `complete=False`) |
| 10 | Run joint miss review | **NOT STARTED** | Blocked on Steps 7–9 (**M2, M3**) | Taxonomy, template & evidence-pack script ready (`m5_next/metrics/`) |
| 11 | Complete D4 metric implementation & regression tests | **DONE WITH PROOF** | M5 solo | `m5_next/metrics/stie_metrics.py` (v1.1.0), `metric_dictionary.md`, `stage_d_to_eval_input.py` (v1.1.0), `stage_d_reconcile.py` (v1.1.0); **31/31 pytest passed** |
| 12 | Canonical instability classification on M2's 9 existing runs | **DONE WITH PROOF** | M5 solo (no M2 reruns) | `m5_next/evidence_v2/stability/all9/` & `restricted_007_009/` (793 passing, 3 skipped, 0 unstable in 9-run sample) |
| 13 | BugsInPy correction against real raw logs | **DONE WITH PROOF** | M5 solo | `m5_next/evidence_v2/bugsinpy/` (10/10 bugs, 10/11 triggers valid, bug 6 `test_async_as_identifier` = `fixture_error`, `_black_version.py` workaround disclosed) |
| 14 | Five-revision integration + pre-oracle metrics + legacy 292/354 resolution | **IN PROGRESS** | M5 pre-oracle 5-rev pipeline **DONE** (`build_5rev_eval_input.py` + `integrated_5rev_pre_oracle/`); recall blocked on Step 7 (**M2** oracle) & **Hassan** (`L-5` 292/354 rule) | `integrated_5rev_pre_oracle/arm_summary.csv` (Arms A/B `68.5%` med reduction / `85.6%` dur-weighted vs `m4_cov` `37.1%` / `6.4%` vs `testmon` `68.6%` / `85.6%`; Arms C/D quarantined; recall `N/A`), `five_revision_reconciliation.csv`, `diag_42047e10_{cov,static}/` |
| 15 | Finalize & preregister thresholds | **BLOCKED** | **Hassan** (L-10), depends on Step 14 pilot review | Draft protocol in `m5_next/metrics/experiment_protocol.md` |
| 16 | Main integrated A–D evaluation (5 approved fixes) | **BLOCKED** | Blocked on Steps 6, 7, 9, 15 (**M2, M3, M4, Hassan**) | Calculator v1.1.0 ready and tested |
| 17 | Hand off accepted metrics package to M1 (CLI/HTML) | **NOT STARTED** | **M1 (Ahmed MHD Bassem)** assignment + Step 16 | Not yet assigned per leader message |
