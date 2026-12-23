# Coordination log (one row per question; record answers verbatim)

Status values: Open / Answered / Decided. "Decided" is only for decisions that the leader made.

## M2 - attempt contract and reference evidence
| ID | Question | Asked | Answer | Status | Evidence |
|---|---|---|---|---|---|
| M2-1 | Is the flat v1.0.0 record the canonical format? | | Yes, with two corrections: schema_version in all 7164 records; skip_reason only on skipped records (27 = 3 per run) | Answered | docs/coordination/M2_reply_verbatim.md, point 1 |
| M2-2 | Are started_at / finished_at suite-level? | | Yes: JUnit suite timestamp truncated to seconds; finished_at = start + suite time. meta.json has separate host-side times | Answered | point 2 |
| M2-3 | Meaning of the `error` outcome | | pytest setup, teardown or collection error; none in nine runs; worst outcome wins; xfail = skipped with reason | Answered | point 3 |
| M2-4 | Python and pytest versions in the records? | | Not in records or meta.json; implied by image_id (Python 3.12.16, pytest 9.2.0); keep out of 1.0.0 | Answered | point 4 |
| M2-5 | Is run_id + test_id the uniqueness key? | | Yes within the nine runs; not enforced across machines; repeat_index restarts per set | Answered | point 5 |
| M2-6 | Agree with the 1.0.0 / 2.0.0 split and adapter? | | No objection; final decision is M5's and the leader's | Answered | point 6 |
| M2-7 | Canonical-image full-suite runs at the head of each revision in M4's set, and "base + head-test overlay" runs for labels (3 repeats each, restricted runner) | | | Open | message to M2 |

## M4 - coverage provenance and baseline data (received 2026-12-12; also on branch `codespace-zany-broccoli-...`, folder `experiments/m4/`)
| ID | Request | Answer / file received | Status |
|---|---|---|---|
| M4-1 | fix_shas.csv with parents | Received: five fixes (5619, 5666, 5683, 5686, 5687), single-parent commits | Answered |
| M4-2 | Parent-revision coverage snapshots | NOT produced. Needs one image per parent revision and Docker; only the pinned-commit snapshot exists. Documented in the handoff README | Answered (not available); commitment or formal infeasibility date open |
| M4-3 | Selected IDs: path, Coverage.py, testmon | Path and Coverage.py received (coverage-only, coverage-conservative); testmon NOT produced | Partly answered |
| M4-4 | Snapshot provenance | Received (snapshot-provenance.json; scope src + action/main.py, ctrace, Python 3.12.16) | Answered |
| M4-5 | Shared revision and test inventory | Revisions final; test inventory covers the pinned commit only (796) | Partly answered |
| M4-6 | Which M4 selector is arm A and which is arm B? (coverage-only vs coverage-conservative; file-level vs function-level) | | Open |
| M4-7 | Will parent snapshots and testmon be produced, and by when? If not, a written statement | | Open |
| M4-8 | Is the five-fix set the official revision set? (M5's Stage D pilot used eight other fixes; only 5666 overlaps) | | Open |
| M4-9 | blackd tests map only to src/blackd and are never selected; considered for the fallback? How are tests added by a fix handled? | | Open |
| M4-10 | Overhead evidence (paired timings, Colima/Rosetta host): which figures does M4 consider canonical, and how do collection, export and storage map to M5's metrics? | | Open |

## M3 - static / hybrid selector (branch `member_3`: phases 1-4 and hybrid_selector; one sample run, base = pinned commit, head = HEAD, 56 tests selected)
| ID | Request | Status |
|---|---|---|
| M3-1 | Output fields agreed (arm id, selected IDs, per-test reason code, fallback flag/reason/tier, analysis duration, completeness) | Open |
| M3-2 | Run for the five revisions in fix_shas.csv, using M4's function-level coverage output as input | Open |
| M3-3 | Handling of blackd tests and of tests added by the fix | Open |
| M3-4 | Joint miss-review format, calibration round and dates | Open |

## Leader - decisions
| ID | Decision | Status |
|---|---|---|
| L-1 | Approve the v1.0.0 (M2) / v2.0.0 (richer) contract split | Open |
| L-2 | Production scope: src (black, blackd, blib2to3) + action/main.py. M4's document says the lead confirmed it; M5 asks for direct confirmation | Open |
| L-4 | Canonical environment: M2's image sha256:97ad1d4c... (Python 3.12.16, pytest 9.2.0, Linux, serial); reference runs 007..009 | Open |
| L-5 | 354 vs 292: the audit's numbers equal the function-style-only counts (292 + 62 class-based = 354; 328 + 204 = 532). Confirm the matching rule | Open |
| L-6 | blackd tests: mandatory fallback, static rule, or accept the risk | Open |
| L-7 | Revision set for the integrated evaluation (M4's five fixes; M5's eight Stage D cases as supplementary) | Open |
| L-8 | Approve the label oracle (head tests overlaid on the base tree, canonical image, 3 repeats) | Open |
| L-9 | Do tests added or changed by the fix always run? | Open |
| L-10 | Thresholds and preregistration (minimum recall, maximum fallback rate, minimum reduction) | Open |
