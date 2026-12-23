# Messages to send (copy and paste; updated 2026-12-23)

> STATUS 2026-12-23:
> - **M2** (`origin/main` @ `69c2bd8`, `origin/member-2-experiment-import` @ `508cdd0`): 9 canonical Docker runs validated (`7,164/7,164`); selected-run and experiment-import harnesses ready.
> - **M4** (`origin/m4-review-response` @ `960ffec`): delivered all 5 parent-revision Docker snapshots, per-revision parent/head inventories, path/Coverage.py/dynamic/testmon selections (2 repeats), and full-suite head runs. Formal Hassan snapshot approval is pending.
> - **M3** (`origin/new_member_3` @ `04211f1`): delivered all 20 A–D outputs (`5 fixes × 4 arms`) under `experiments/m3/evaluation/20261223-015502/`. M5 audited all 20 read-only (`m5_next/evidence_v2/m3_audit/m3_5x4_audit_report.md`).
> - **M5** (`m5-evidence`): completed Steps 1, 3, 5, 11, 12, 13 (oracle spec, D4 metrics v1.1.0 with 31/31 tests, canonical stability, BugsInPy raw-log check, 5×4 audit, integration manifest).

---

## To M2 (Mohamed Gamal)
Hi M2, thank you for the six schema confirmations and the selected-run / experiment-import updates (`69c2bd8` / `508cdd0`). I kept your 9 canonical runs unchanged and verified `7,164/7,164` records (`793` pass, `3` skip, `0` unstable in the 9-run sample).

For Step 6 and Step 8 of Hassan's integration plan, I wrote the exact common-test oracle replay specification and overlay SHA-256 manifest in `m5_next/evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md` and `oracle_overlay_manifest.json` (for M4's five fixes: `fix-5687`, `fix-5619`, `fix-5666`, `fix-5683`, `fix-5686`).

Once Hassan approves L-8, could you:
1. Run the **30 canonical restricted Docker runs** (for each of the 5 fixes: 3 runs on the clean `head_sha` + 3 runs on `base_sha` with only the listed `tests/` files from `head_sha` overlaid, verifying every overlaid file's SHA-256), returning `attempt_records.jsonl`, `junit.xml`, `pytest_stdout.log`, exit codes, and `meta.json`?
2. Confirm current-head pytest node-ID mapping compatibility between M3's `selected_ids.txt`, M4's per-revision inventories, and your restricted runner (Step 8 — no need to rerun the 9 reference runs)?
3. Here are the two `docker image inspect` outputs from my independent load of `black-ref-0aa7ce6.tar.gz` (Docker Desktop 29.10.2 / WSL2 Ubuntu, `overlayfs`; archive SHA-256 `c4616f494c46054a75b7e1b24fb58c17691b05107e0159db048e409a8714eab4` — exact match, no rebuild):
   - `docker image inspect black-ref:0aa7ce6 --format '{{.Id}}'` -> `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` (EXACT MATCH with `IMAGE_DIGEST.txt`)
   - `docker image inspect black-ref:0aa7ce6 --format '{{json .RootFS.Layers}}' | sha256sum` -> `5a6f9e3a00446ab914c6b8c331406f387bdd668f8d3454dd394b68dad02998db  -` (EXACT MATCH with `IMAGE_ARCHIVE.md`)
   Logged in `m5_next/evidence_v2/m2_docker_image_verification.md`.

---

## To M3 (Kirolles Reda)
Hi M3, I audited all 20 of your delivered A–D outputs on `origin/new_member_3` (`04211f1`, `experiments/m3/evaluation/20261223-015502/`) read-only against M4's five parent snapshots and head inventories. Full report: `m5_next/evidence_v2/m3_audit/m3_5x4_audit_report.md` and `m3_5x4_completeness_matrix.csv`.

What already passed (do NOT regenerate everything):
- All 20/20 match M4's parent `snapshot_id`, `snapshot_commit == base_commit`, `base_commit`, `head_commit`, and canonical `head_inventory.sha256`.
- All 20/20 have exact decision counts matching `head_inventory_count`, 0 duplicates, 0 IDs outside the head inventory, and `selected_ids.txt` matches `{RUN, RUN_FALLBACK}`.
- Arms A and B match M4's dynamic selections identically (`253`, `542`, `38`, `110`, `284`).

Specific gaps to close for Step 9 before M2 execution:
1. **Per-test `fallback_flag`:** `decisions[]` has `fallback_tier`, but omits a per-test boolean `fallback_flag` (currently top-level only).
2. **`execution_safe: false` on Arms A, C, D:** Arm A is shadow-only (expected), Arm C is `partial` with no fallback (must stay **quarantined / unsafe** and not treated as a complete comparable arm), and Arm D is `partial` with `PATH_BASED` fallback (`+2 / +62 / +105 / +455 / +101` tests) yet still sets `execution_safe: false` — please confirm whether Arm D is intended to be executable or why `execution_safe` is `false`.
3. **`selection_strategy` on Arms A/B:** currently reports `"HYBRID"` even though Arms A and B are coverage-only.
4. **CRLF line endings:** your committed copies of `experiments/m4/revision-data/inventories/*.txt` use CRLF (raw file SHA differs from M4's LF copies, though canonical hash matches).
5. **M3–M4 contract sign-off** (`contracts/m3-m4-hybrid-contract.md`) and agreeing a date for the **joint miss review** (Step 10) right after M2 finishes the oracle replay.

---

## To M4 (Aly Tamer)
Hi M4, I synced `origin/m4-review-response` (`960ffec`) and reconciled all five parent-revision snapshots, per-revision inventories, baseline selections (`path`, `coverage-only`, `coverage-conservative`, `testmon` 2 repeats, and function-level `dynamic-selection/`), and full-suite head runs into `m5_next/evidence_v2/stage_d_5rev/five_revision_reconciliation.csv`.

Everything is aligned with M3's 20 outputs (Arms A/B match your dynamic selection identically) and with my oracle overlay manifest (`m5_next/evidence_v2/oracle_spec/oracle_overlay_manifest.json`). Two quick confirmations for our log:
1. Confirm that `dynamic-selection/` is the intended coverage input for Arms A/B, and confirm how your `experiments/m4/overhead-evidence/` paired timings map into M5's separate overhead columns (collection, export, storage/DB size, rerun cost).
2. Once Hassan approves `decisions/m4-snapshot-approval.md` (option `(a)` vs `(b)`), confirm there are no further changes to the five parent snapshots or `fix_shas.csv`.

---

## To Hassan (Team Leader)
Subject: M5 Steps 1–17 Status Matrix & Integration Evidence v2

Hi Hassan, I synced `m5-evidence` (`496a9e5`) and audited M2 (`69c2bd8`), M4 (`960ffec`), and M3 (`04211f1`) read-only without duplicating M2's canonical runs or asking M3/M4 to recreate valid deliverables.

Attached / committed in `m5_next/evidence_v2/`:
- **Steps 1–17 status table** (`STEPS_1_TO_17_STATUS.md`) with exact statuses (`DONE WITH PROOF` / `IN PROGRESS` / `BLOCKED` / `NOT STARTED`), responsible members, SHAs, and artifact paths.
- **Step 1:** Frozen integration baseline manifest (`integration_baseline_manifest.json`, 29 hashed artifacts).
- **Step 3 (P0.2):** 5×4 M3 × M4 completeness audit (`m3_audit/m3_5x4_completeness_matrix.{csv,json}`, `m3_5x4_audit_report.md`) — 20/20 match M4 snapshots/inventories; Arm C explicitly quarantined (`partial`, no fallback); gaps sent to M3.
- **Step 5 (P0.1):** Common-test oracle replay specification and SHA-256 overlay manifest (`oracle_spec/ORACLE_REPLAY_SPEC.md`, `oracle_overlay_manifest.json`) — legacy 11 Windows pilot labels explicitly separated/excluded.
- **Step 11 (P1.1):** Upgraded D4 metric calculator `stie_metrics.py` (`v1.1.0`), `metric_dictionary.md`, `stage_d_to_eval_input.py`, `stage_d_reconcile.py` — added duration-weighted reduction, separate relative time saved, storage/DB/rerun/worker columns, paired E2E speedup ratios, explicit duplicate-ID detection (`--strict-duplicates`), and distinct JUnit `<error>` vs `<failure>`. **31/31 metric tests** and **56/56 contract tests** pass.
- **Steps 12–14 (P1.2–P1.4):** Canonical 9-run instability classification (`793` pass, `3` skip, `0` unstable — no M2 reruns), BugsInPy correction verified on real raw logs (`10/10` bugs, `10/11` valid triggers, `_black_version.py` workaround disclosed), 5-revision reconciliation (`stage_d_5rev/`), and legacy `292+62=354` proof (`stage_d_pilot_v11/`).

Decisions needed from you to unblock Steps 2, 4, 6, 14, 15:
- **L-1:** Approve `v1.0.0` (M2) / `v2.0.0` (richer) contract split (`PRODUCER_CONSUMER_COMPATIBILITY_MATRIX.md`).
- **M4 snapshot approval:** Approve `decisions/m4-snapshot-approval.md` (and choose option `(a)` vs `(b)`).
- **L-8:** Approve the common-test oracle replay spec (`ORACLE_REPLAY_SPEC.md`) so M2 can execute the 30 canonical Docker runs.
- **L-4 / L-2 / L-6:** Confirm canonical Docker environment (`sha256:97ad1d4c...`), production scope (`src/` + `action/main.py`), and `blackd` process-pool policy.
- **L-5:** Confirm matching rule for legacy `d_42047e10` (`292` function-only vs `354` exact including 62 class-based IDs) or approve keeping legacy pilot quarantined.
- **L-10:** Preregister numeric thresholds after pilot review and before the main A–D run.
