# Compatibility note (DRAFT) - M2, M3, M4, M5

| | Record shape | Status |
|---|---|---|
| **M2** reference runs | `attempt.v1.schema.json` (version 1.0.0): flat, one record per test per run, key = run_id + test_id. Nine runs, 7164 records, all valid. Originals are never modified. | Canonical evidence |
| **Evaluation / selector records** | `attempt.v2.schema.json` (version 2.0.0): adds repository, base/head SHA, strategy and arm, unique attempt id, retry chain, failure class, explicit partial status, environment and tool versions. | Draft; needs approval |
| **Bridge** | `adapters/m2_v1_to_v2.py` converts v1 to 2.0.0 for the integrated evaluation (inputs read-only; every derived field listed in `notes`; original outcome kept in `x_m2_original_outcome`). 4776 converted records validate. | Draft |

Why two versions: M2's records already say `schema_version: "1.0.0"` but have a different shape from the first draft of the richer contract, so the richer one is numbered 2.0.0. A version string alone proves nothing; both validators check the shape.

## Differences M2 -> 2.0.0 (what the adapter has to derive)
| 2.0.0 needs | M2 v1 has | Adapter |
|---|---|---|
| repository | not recorded (implicit psf/black) | constant, noted as derived |
| base_sha / head_sha | `commit_sha` only | head = commit_sha, base = null |
| strategy / mode / arm | none | `reference_full` / `full_suite` / no arm |
| unique attempt_id, attempt_number, previous_attempt_id | none (run_id + test_id) | synthesized id, attempt_number 1 |
| repeat group | `repeat_index` | group from the run-id prefix and commit, total from `--group-total` |
| failure class | `error_signature` text only | assertion if it starts with AssertionError, else unknown |
| skip category | free-text `skip_reason` | derived from keywords |
| environment: OS, Python, tool versions | `image_id` only; Python/pytest are in README/Dockerfile | `--python`, `--pytest` arguments |
| per-test start time | suite start/end only | kept as run-level time, flagged in notes |
| outcome `error` | exists, none observed | failed / unknown (open decision) |
| outcome `missing` | exists, none observed | partial (never a pass) |

## M2's confirmation (see `docs/coordination/M2_reply_verbatim.md`)
- The flat record is the intended 1.0.0. `schema_version` is in all 7164 records; `skip_reason` exists only on skipped records (27 = 3 per run).
- `started_at` / `finished_at` are suite-level: the JUnit suite timestamp truncated to seconds, and that plus the suite time. `meta.json` holds separate host-side times.
- `error` = pytest setup, teardown or collection error (never observed). Worst outcome wins: error > failed > passed > skipped. xfail is `skipped` with a reason; an unexpected pass is `failed`.
- Python 3.12.16 and pytest 9.2.0 are implied by `image_id`, not recorded. They stay out of 1.0.0 and are filled in by the adapter for 2.0.0.
- `run_id + test_id` is unique within the nine committed runs. `run_id` is NOT enforced unique across machines (`runs/` is git-ignored) and `repeat_index` restarts at 1 in each set. Qualify the key with the source file's SHA-256 when combining evidence from several places.
- Run groups: run-001..003 (`rep-*`, unrestricted), run-004..006 (`v2-*`, unrestricted, meta_version 2), run-007..009 (`v3-*`, restricted through `security/run_restricted.sh`, meta_version 3). **M2 names 007..009 as the reference runs.** The records' `config` field does not say whether a run was restricted; only `meta.json` (`execution_mode`) does.
- M2 does not object to the 1.0.0 / 2.0.0 split and the adapter. The final decision is the leader's.

## What M3 and M4 need to do
- Selector and baseline runs should emit 2.0.0 records (arm A to D, `fallback_enabled`, exact selected test IDs, base/head SHAs, analysis duration) or give M5 enough to build them. Their reason codes go in `x_` fields until the team agrees on names.

## Open decisions
1. Leader: approve the 1.0.0 (M2) / 2.0.0 (richer) split and where `contracts/` lives in the team repo.
2. M2: the six questions in `docs/messages_to_team.md`.
3. All: a unique key for attempts that are not full-suite reference runs.
