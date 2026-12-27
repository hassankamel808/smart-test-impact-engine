# Coordination log (one row per question; record answers verbatim)

Status values: Open / Answered / Decided. "Decided" is only for decisions that the leader made.
Updated: 2026-12-27 UTC against `origin/main` (`69c2bd8`), `origin/m4-review-response` (`1bbf2cc`), `origin/m3_update` (`a5f4cd7`), and `m5-evidence` (`466fb0e` + M3 `a5f4cd7` refresh).

## M2 - attempt contract, Docker image, and reference evidence
| ID | Question | Asked | Answer | Status | Evidence |
|---|---|---|---|---|---|
| M2-1 | Is the flat v1.0.0 record the canonical format? | | Yes, with two corrections: schema_version in all 7164 records; skip_reason only on skipped records (27 = 3 per run) | Answered | `docs/coordination/M2_reply_verbatim.md`, point 1 |
| M2-2 | Are started_at / finished_at suite-level? | | Yes: JUnit suite timestamp truncated to seconds; finished_at = start + suite time. meta.json has separate host-side times | Answered | point 2 |
| M2-3 | Meaning of the `error` outcome | | pytest setup, teardown or collection error; none in nine runs; worst outcome wins; xfail = skipped with reason | Answered | point 3 |
| M2-4 | Python and pytest versions in the records? | | Not in records or meta.json; implied by image_id (Python 3.12.16, pytest 9.2.0); keep out of 1.0.0 | Answered | point 4 |
| M2-5 | Is run_id + test_id the uniqueness key? | | Yes within the nine runs; not enforced across machines; repeat_index restarts per set | Answered | point 5 |
| M2-6 | Agree with the 1.0.0 / 2.0.0 split and adapter? | | No objection; final decision is M5's and the leader's | Answered | point 6 |
| M2-7 | Execute common-test oracle replay in canonical Docker image `sha256:97ad1d4c...` (5 fixes × 2 trees × 3 repeats = 30 runs, restricted runner) and confirm current-head pytest node-ID mapping | | Spec & overlay manifest ready (`evidence_v2/oracle_spec/`); awaiting Hassan L-8 approval & M2 execution | Open | `m5_next/evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md` |
| M2-8 | Download link & independent load verification of `black-ref-0aa7ce6.tar.gz` | 2026-12-23 | Received Google Drive link from M2; loaded on Docker Desktop 29.10.2 (WSL2 Ubuntu, `overlayfs`). Archive SHA-256 (`c4616f49...`), Image ID (`sha256:97ad1d4c...`), and Layer Fingerprint (`5a6f9e3a...`) ALL matched M2's recorded values byte-for-byte. | Answered (verified) | `m5_next/evidence_v2/m2_docker_image_verification.md` |

## M4 - coverage provenance and baseline data (`origin/m4-review-response` @ `1bbf2cc`)
| ID | Request | Answer / file received | Status |
|---|---|---|---|
| M4-1 | fix_shas.csv with parents | Received: five fixes (`5619`, `5666`, `5683`, `5686`, `5687`), single-parent commits; **frozen by M4 (2026-12-24)** | Answered |
| M4-2 | Parent-revision coverage snapshots | **COMPLETED by M4 (2026-12-19)** in Docker images built `FROM` the pinned M2 image (`experiments/m4/revision-data/snapshots/`); **frozen by M4 (2026-12-24)**; PR opening for Hassan formal approval (`decisions/m4-snapshot-approval.md`, option `(b)`) | Answered (PR approval pending) |
| M4-3 | Selected IDs: path, Coverage.py, testmon | **COMPLETED by M4**: path, coverage-only, coverage-conservative, function-level dynamic selection, and testmon (2 repeats per fix pair, pytest-testmon 2.4.2) | Answered |
| M4-4 | Snapshot provenance | Received (`dynamic-selection/<fix>.provenance.json` + parent `manifest.json`; selector v4 with `known_limitations`) | Answered |
| M4-5 | Shared revision and test inventory | **COMPLETED by M4**: per-revision parent and head inventories (`experiments/m4/revision-data/inventories/`), 796 canonical control match | Answered |
| M4-6 | Which M4 selector is arm A and which is arm B? | **Confirmed by M4 (2026-12-24):** function-level `dynamic-selection/` outputs are the official coverage input for Arms A & B (matching M3 identically across all 5 fixes); `path`, file-level `coverage-only`, `coverage-conservative`, and `testmon` are benchmarks reported alongside the arms. (`docs/coordination/M4_reply_verbatim.md`) | Answered |
| M4-7 | Formal snapshot approval record & contract acceptance | M4 accepted M4 fields in principle (2026-12-24), froze `fix_shas.csv` and the 5 parent snapshots, and is opening a PR for Hassan's formal approval of `decisions/m4-snapshot-approval.md` (option `(b)`) | Answered (Hassan PR pending) |
| M4-8 | Confirm five-fix set is official revision set | Confirmed frozen by M4 (2026-12-24); M5's 8-case Windows pilot kept separate/supplementary; no fault-recall claims before canonical oracle replay | Answered |
| M4-9 | `blackd` process-pool tests and new-at-head tests | New-at-head tests explicitly selected by M4 (`NEW_TEST_AT_HEAD`, `CHANGED_TEST_FILE`, `CHANGED_TEST_DATA`); `blackd` policy decision open (L-6) | Partly answered |
| M4-10 | Canonical Docker overhead evidence mapping | **Confirmed by M4 (2026-12-24):** per-fix Docker evidence provides `coverage_collection_s`, `coverage_export_s`, `storage_bytes`, and `db_size_bytes` (single-run, kept separate from the 3-repeat canonical-host `paired-timings.csv`); `worker_seconds` = `N/A` (not measured); `rerun_cost_s` = `N/A` until measured/defined (definition clarified in `metric_dictionary.md` v1.1.0). (`docs/coordination/M4_reply_verbatim.md`) | Answered |

## M3 - static / hybrid selector (`origin/new_member_3` @ `04211f1`; `origin/m3_update` @ `a5f4cd7`)
| ID | Request | Status |
|---|---|---|
| M3-1 | Output fields & execution safety agreed & validated (`a5f4cd7` run `20261225-182416` audited in `evidence_v2/m3_audit/m3_update_a5f4cd7_audit.md`): **FIXED** per-test `fallback_flag` (20/20), `COVERAGE_ONLY` on A/B (20/20), AND `plan_execution` safety bug (all 15 unsafe/incomplete arms A/C/D now emit `DISPATCH_FULL_SUITE` + `expanded_to_full_suite=true` + full head inventory; Arm B emits `DISPATCH_SELECTION`; 20/20 schema + 20/20 safety pass in `test_logs/m3_m4_m1_live_handoff_validation.log`). M3 deleted 3 zip files and stated `m3_update` is a staging branch that will not be merged directly to `main`. **Still open:** formal M3 confirmation of `20261225-182416` as official & acceptance of `contracts/m3-m4-hybrid-contract.md` (clean PR hygiene to be checked on merge PR). | Partly answered (20/20 schema + 20/20 safety pass; contract sign-off open) |
| M3-2 | Run for the five revisions in `fix_shas.csv` | **Delivered & integrated pre-oracle** (`a5f4cd7` run `20261225-182416` -> `evidence_v2/integrated_5rev_pre_oracle/`); Arms A (shadow candidate) & B (enforced dispatched) computed (`5/5`, median reduction `68.5%`, duration-weighted `85.6%`); Arms C & D safely expand to `DISPATCH_FULL_SUITE` at execution time and remain quarantined (`complete=False`) in official metrics with descriptive table published separately |
| M3-3 | Handling of `blackd` tests and tests added by the fix | Open |
| M3-4 | Joint miss-review format, calibration round and dates (BA011-18, 28–31 Dec, starts after M2 oracle labels & M3 fixes) | Open |
| M3-5 | Shared `fault_labels.schema.json` contract (M3 proposed v1.0 on 2026-12-24; M5 drafted `m5_next/contracts/fault_labels.schema.json` with P0.1 provenance, `repeats_required>=3`, `excluded_tests`, fixtures & tests + `tools/validate_oracle_replay.py`) | Open (awaiting M3 & Hassan confirmation) |

## Leader - decisions
| ID | Decision | Status |
|---|---|---|
| L-1 | Approve the `v1.0.0` (M2) / `v2.0.0` (richer) contract split | Open |
| L-2 | Production scope: `src` (`black`, `blackd`, `blib2to3`) + `action/main.py` | Open |
| L-4 | Canonical environment: M2's Docker image `sha256:97ad1d4c...` (Python 3.12.16, pytest 9.2.0, Linux, serial; 793 pass, 3 skip, 796 total); reference runs `007..009`. Non-Docker Windows runs (780 pass, 16 skip) remain supplementary only | Open |
| L-5 | `354` vs `292`: legacy `d_42047e10` audit reproduced as function-style-only (`292 + 62 class-based = 354`; `328 + 204 = 532`). Confirm matching rule | Open |
| L-6 | `blackd` tests: mandatory fallback, static rule, or accept the risk | Open |
| L-7 | Revision set for the integrated evaluation (M4's five fixes; M5's eight Windows Stage D cases as supplementary) | Open |
| L-8 | Approve the common-test oracle replay spec (`evidence_v2/oracle_spec/ORACLE_REPLAY_SPEC.md`) | Open |
| L-9 | Do tests added or changed by the fix always run? | Open |
| L-10 | Thresholds and preregistration (after pilot review, before main run) | Open |
