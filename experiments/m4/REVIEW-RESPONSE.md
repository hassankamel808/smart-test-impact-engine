# M4 response to leader reviews 1 and 2

Date: 2026-12-19. Each item is marked **Completed**, **Partially completed**, **Blocked** or **Not implemented**, with the evidence for it.

- Full report: [research/member-4-baselines-ml.md](../../research/member-4-baselines-ml.md), in the 12 sections requested.
- Commands, exit codes and checksums: [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

**Summary.**

- Every historical selection now uses coverage collected at **that fix's own parent**, inside an image built `FROM` the pinned M2 image, against that revision's own test inventory.
- All five outputs are `selection_status: complete`, traceable per test, and validated.
- testmon has actually run on the same pairs.
- The M3/M4 integration has been demonstrated on unmodified M3 code.
- Still open:
  - formal approval: **leader**
  - contract sign-off and three changes on M3's side: **M3**
  - fault labels and recall: **M5**

---

## Review 1, section 17: direct answers

**Q1. Why was the same `0aa7ce69` snapshot used for all five fixes?**
The workstation used for the first submission (Windows 10 1909) can't run Docker, and the parent snapshots must be collected in Docker. So the earlier outputs were a qualified pilot.
**Completed now.** All five parents were collected on 2026-12-19 in a Codespace with Docker. The selections were regenerated from them. The pilot remains only in git history (`3aeed22`).

**Q2. Can you produce parent-specific snapshots and inventories for all five fixes?**
**Completed, for all five.** None was irreproducible.

| Fix | Parent | Snapshot ID | Parent / head tests |
| --- | --- | --- | --- |
| fix-5687 | `8f4a058e` | `d5eb7d06…` | 787 / 796 |
| fix-5619 | `ca3def85` | `880f5587…` | 784 / 786 |
| fix-5666 | `a2673740` | `41f2cda0…` | 784 / 784 |
| fix-5683 | `4724f13b` | `3df0df03…` | 782 / 783 |
| fix-5686 | `57482969` | `0d4717fb…` | 781 / 782 |

- Files: [revision-data/snapshots/](revision-data/snapshots/) and [inventories/](revision-data/inventories/).
- **Recipe control:** rebuilding `0aa7ce69` with the same recipe reproduces the canonical 796-node inventory exactly.

**Q3. How are tests added or modified by the fix handled?**
**Completed.** They are handled explicitly against the head inventory and never silently dropped:

| Case | Handling |
| --- | --- |
| Changed or added test module | every test in it is selected (`CHANGED_TEST_FILE`) |
| Changed fixture | the matching parametrisations (`CHANGED_TEST_DATA`), otherwise the full suite |
| Test at head but not at base | selected (`NEW_TEST_AT_HEAD`) |
| Deleted test | recorded, not selectable |
| Renamed test | handled as deleted plus new, so selected |
| Untrusted footprint | always included |

**Real example: fix-5687.** It modifies `tests/test_black.py` and adds 4 doctest fixtures, so its head has 9 tests that don't exist at the parent. All 9 are selected: 228 tests come from the changed module and 4 from the changed fixtures. They are listed in `dynamic-selection/fix-5687.provenance.json` under `new_tests_at_head`. Synthetic cases are covered by `dynamic-selection-tests` (15 tests, exit 0).

**Q4. Has M3 agreed to the AST/function mapping and the interface? Where is the contract?**
**Blocked on M3.**
- The proposal is [contracts/m3-m4-hybrid-contract.md](../../contracts/m3-m4-hybrid-contract.md). It names M3 as the authoritative source of changed symbols, and marks M4's extraction as interim until M3 exports `changed_symbols.json`.
- The agreed Hybrid JSON fields are unchanged.
- M3 hasn't signed yet. The integration demo gives M3 the concrete items to agree (review 2 below).

**Q5. Where is the per-test selection evidence?**
**Completed.** `dynamic-selection/<fix>.trace.json` covers every selected test. For a coverage hit it gives:
- the source file and qualified function
- the function's span in the snapshot
- the changed base and head lines
- the test's covered lines inside that function
- the snapshot ID

`<fix>.provenance.json` gives the snapshot ID, commit, image digest, scope and inventory hashes. It now has its own schema, which `validate_dynamic_selection.py` checks (5/5 pass).

**Q6. Who approved the source scope and snapshot IDs, and where?**
**Blocked on the leader.** Nobody has formally approved them yet.
- "Leader-confirmed scope" in the earlier documents meant a verbal confirmation. It was not a record.
- The single record is [decisions/m4-snapshot-approval.md](../../decisions/m4-snapshot-approval.md). It lists scope, commit, image, inventory, snapshot ID and intended use for the canonical snapshot and all five parent snapshots. It takes effect when you approve it in the PR review, and M4 won't edit it afterwards.
- One decision is needed in it: how strict mode should treat revision images (option (a) or (b), described there).

**Q7. Why was testmon unpinned, and when will runs exist?**
**Completed.**
- The Dockerfile was an early version. Now `pytest-testmon==2.4.2` is installed `--require-hashes --no-deps` and its version is asserted at build time.
- Runs exist for all five pairs: fresh state at the parent, a copied state at the head, exact IDs, timing and exit codes ([stage-d-handoff/selected-tests-testmon.csv](stage-d-handoff/selected-tests-testmon.csv), [revision-data/testmon/](revision-data/testmon/)).
- There are three runs per pair (two repeats added on 2026-12-22). All three selected identical test IDs ([testmon-repeats/](testmon-repeats/README.md)).

**Q8. Are the historical benchmark and fault labels deferred to M5?**
**Split.**
- **M4 (completed):** revision pairs, parent and head inventories, parent snapshots, parent and head full-suite outcomes, and the exact selections of all three selectors.
- **M5 (blocked):** fault-revealing labels, recall and miss analysis.
- One fact matters for M5: **every suite passes at both revisions of every pair**. So labels need an oracle, for example the fix's new tests run against the parent's source. Choosing that oracle is M5's decision.

**Q9. Reconciling 730/796, 786/796 and 788/796**

| Experiment | Scope | Mapped | Condition |
| --- | --- | ---: | --- |
| coverage-004 | `src/black` only | 730 | clean |
| coverage-005 | adds `src/blackd` and `action`, **not** `src/blib2to3` | 786 | finalization warning, no clean phase results |
| Canonical | `src/**` and `action/main.py` (approved scope) | 788 | clean, outcomes equal M2's |

- 730 → 786 is the scope widening.
- 786 → 788 adds the two `blib2to3` tokenizer tests.
- The remaining 8 are untrusted by cause (subprocess, Windows-only branch, docs or optional-config check).

These are separate datasets ([report, section 4](../../research/member-4-baselines-ml.md#4-coverage-collection-methodology)). Each parent snapshot has 7 untrusted tests, because the eighth is added by fix-5687.

**Q10. Where is the 12-part report?**
**Completed:** [research/member-4-baselines-ml.md](../../research/member-4-baselines-ml.md). Sections that depend on M5 or on approval say so and name the blocker.

**Q11. Were the contract tests and the collection pipeline rerun from a clean environment?**
**Completed** on 2026-12-19, from a fresh clone.

| Run | Result |
| --- | --- |
| Snapshot contract tests | 19 tests, exit 0, including 12 new edge-case tests |
| Selector tests | 15 tests, exit 0 |
| Full pipeline | exit 0 |
| Head full suites | exit 0 |
| Integration demo | exit 1 by design: one FAIL caused by M3's input |

- Logs: [revision-data/logs/](revision-data/logs/). Checksums: `revision-data/SHA256SUMS` (169 files).
- The overhead measurements were not rerun. They remain from the original host.

**Q12. How are added, deleted and renamed production files handled?**
**Completed.** Changes come from `git diff --name-status -M`.

| Change | Handling |
| --- | --- |
| Added file, or file absent from the snapshot | full suite (`FULL_SUITE_FALLBACK`) |
| Deleted file | file-level coverage of it at the snapshot |
| Renamed file | function-level, through the old path |

Each case is recorded in `provenance.changes[].handling` and tested on synthetic repositories. The five real fixes only modify files.

---

## Review 1, section 16: priority list

| # | Item | Status | Evidence |
| --- | --- | --- | --- |
| P0-1 | Resolve the single-snapshot use | **Completed** | parent snapshots; `summary.csv` shows `base revision` for every fix |
| P0-2 | Parent snapshots and inventories | **Completed** (5/5) | Q2 |
| P0-3 | Added and modified tests | **Completed** | Q3 |
| P0-4 | M3 alignment and a shared contract | **Blocked on M3** | contract proposal and integration demo, Q4 |
| P0-5 | Per-test evidence and provenance | **Completed** | Q5, provenance schema |
| P0-6 | Approved scope and approval mechanism | **Partially completed**: the mechanism and record exist; approval **blocked on the leader** | Q6. The approval list is caller-supplied and never read from a snapshot. New tests show a manifest can't approve itself |
| P1-7 | Pin testmon and run it | **Completed** (three runs per pair) | Q7 |
| P1-8 | Path, coverage and testmon on the same revisions | **Completed** for selection sizes; recall **blocked on M5** | [selection-summary.csv](stage-d-handoff/selection-summary.csv), report section 9 |
| P1-9 | Revision-level handoff for M5 | **Completed** | [stage-d-handoff/README.md](stage-d-handoff/README.md) |
| P1-10 | One fallback calculation | **Completed** | `mapping.py` is the only definition. Audit, timing, both selectors and the pipeline use it or its `mapping-status.csv` |
| P1-11 | Reproducible logs | **Completed** | Q11 |
| P2-12 | Added, deleted and renamed sources | **Completed** | Q12 |
| P2-13 | Stronger schema and validation | **Completed** | SHA, test-ID, enum and uniqueness rules in the selection schema, a new provenance schema, and cross-file checks in the validator |
| P2-14 | 12-part report | **Completed** | Q10 |
| P2-15 | Limited performance claims | **Completed** | report section 11 keeps selection size, selector cost, collection cost and wall-clock as separate claims, and makes no general speed-up claim |
| P2-16 | Limitations and ML criteria | **Completed** | report section 12. ML stays no-go, with six conditions for reconsidering |

**Other points from review 1**

- **§4.3 snapshot edge cases: completed.** New tests cover:
  - a manifest claiming its own approval
  - strict mode without the ID in the caller's profile
  - a profile copied from another commit
  - an artifact in a symlinked subdirectory
  - a symlinked manifest
  - a symlinked snapshot root (resolved once; documented)
  - a symlink in the store path
  - absolute, `..`, `.`, `//`, backslash and empty artifact paths
  - a directory named as an artifact
  - two artifacts sharing a file
  - a file changed during the store's copy (nothing is published)
  - the store edited after publication (retrieval fails)
- **§5.1 selection size is not effectiveness: kept.** The 32.04% figure is described only as a test-count reduction.
- **§8 path baseline:** intentionally the simplest rule, frozen, applied to all five pairs on their own inventories. It falls back to the full suite on 4 of 5 pairs, and that is reported, not tuned.
- **§11 timing questions.** The answers are in report section 11: one host, the same container and limits, and three independent serial repeats, each with a fresh snapshot and store, so the cold path is genuinely cold. Selected and full runs were measured identically. Commands are in `coverage-overhead-analysis.md` and raw logs in `overhead-evidence/`.
- **§12 shared inventory:** labelled as a single-revision stability inventory. The cross-revision data is `revision-data/`.

**One new observation for you.** On all five pairs, every test testmon selected is also in M4's function-level selection. M4's only extra tests are its mandatory fallback tests (7 per fix; 4 for fix-5687). The two tools were built independently, so this is a useful consistency check. It is **not** evidence of fault detection.

---

## Review 2: M3/M4 integration

Details and logs: [integration-demo/README.md](integration-demo/README.md). Run: `bash experiments/m4/integration-demo/run_demo.sh fix-5666`. M3 code: `origin/member_3` at `129012a`, unmodified.

| # | Point | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Keep the agreed JSON interface | **Completed** | No field was renamed or removed. M3 loads the file as is. The new `reason` values await M3's confirmation |
| 2 | Output-path integration | **Completed** | `export_for_hybrid.py FIX M3_CHECKOUT` validates, then writes M3's expected `src/output/m4_results.json` and `m4_provenance.json`. M3's path is unchanged |
| 3 | Same revision pair | **Completed** for M4. **Finding for M3** | M3's commit check passes with identical full SHAs. But 4 of M3's 48 static tests for fix-5666 exist only in later Black commits (PRs #5749 and #5832, December), so M3's static analysis was run on a newer checkout than the SHAs it reports |
| 4 | Respect partial status | **Completed** for M4. **Finding for M3** | M4 reports `complete` only when it is. With the earlier partial pilot and no static file, **Arm D** widens to 565 tests, but **Arm C** returns exactly the partial 39-test M4 set (labelled `partial`, not widened). `DYNAMIC_ONLY` no longer exists in M3's current code; Arm C is now the equivalent risk. The rule is M3's and yours |
| 5 | Standardise test metadata | **Partially completed**. M4 side done; **M3 side blocked** | M4 emits real pytest node IDs and repository-relative paths, and all 38 resolve and run. M3's final IDs (`tests.test_x::name`) aren't executable (pytest exit 4). Its static `test_file` values are Windows absolute paths, and 2 IDs use `Class.method` |
| 6 | Preserve fallback and provenance | **Partially completed**. **Blocked on M3** | `m4_provenance.json` is placed next to M3's output, and M4's status reaches `completeness_reason`. But `hybrid_results.json` has no field for M4's `fallback`, `fallback_reason` or snapshot ID |
| 7 | Keep M4 isolated from M3 | **Completed** | No M3 file was changed. The demo runs M3 from `git archive` and checks the hash of `hybrid_selector.py` |
| 8 | Combined-behaviour demonstration | **Completed** (13 PASS, 1 FAIL, 5 FINDING) | [verification.json](integration-demo/results/fix-5666/verification.json). The FAIL is "every final Hybrid ID is executable": 6 of 86 fail, all from M3's static input. M4's IDs all resolve, and the resolved 435-test selection ran in the pinned image (432 passed, 3 skipped) |

**Requests for M3** (M4 will not make these changes):

1. Emit pytest node IDs and repository-relative paths in the final output.
2. Analyse the exact base and head checkouts.
3. Carry M4's `fallback`, `fallback_reason`, `selection_status` and the provenance reference into `hybrid_results.json`.
4. Decide what Arm C does with a partial M4 input when static is unavailable.
5. Sign the contract.

## What needs your action

1. **Approve or amend** [decisions/m4-snapshot-approval.md](../../decisions/m4-snapshot-approval.md), and choose (a) or (b) for strict validation of revision images.
2. **Agree with M3** the Arm C rule for partial input, and the items above.
3. **Ask M5** to choose the label oracle. Every suite passes at every revision, so labels can't come from natural failures.

---

## Follow-up to the leader's checkpoint review (2026-12-23)

**Leader decisions received by message.** Formal approval still depends on the leader completing [the approval record](../../decisions/m4-snapshot-approval.md), which M4 has not edited.

- **Snapshots:** option **(b)**, compatible and listed, not strict. Strict validation is unchanged.
- **Arm C:** full suite when M4 is partial and M3's static result is unavailable, and on a commit mismatch. M3 implements and tests it.

| Item | What M4 did | Still open |
| --- | --- | --- |
| Tests at `960ffec`, C4, C5, C14, C16 | All checks run on a clean clone, exit 0 ([head-verification/](head-verification/README.md)) | none |
| C3, C15: cached functions | The rule now follows calls by name across modules, with regression tests, including one that documents the remaining blind spot | import aliases, callbacks and dynamic dispatch are not followed |
| C6, C18: image lineage | The pipeline now verifies layers, label and source for every image. All 10 second-host images pass | the original Codespace images were not re-examined |
| C12: stale or incomplete evidence | A partial M4 result now always selects the full suite (`PARTIAL_EVIDENCE`), and the validator enforces it | Arm C and commit mismatch: **M3** |
| Limits in the provenance | Every provenance file has `known_limitations` | none |
| C10, C11, C20 | No change by M4 | contract, reason values, integration rerun: **M3** |
| C19, C21 | No change by M4 | scope, canonical snapshot and approval record: **leader** |
| C9: recall and miss analysis | No claims made | fault oracle and labels: **M5** |

The five `<fix>.json` selections and traces are unchanged by these edits. Only the provenance files changed (`generator` and `known_limitations`). The agreed Hybrid fields and the contract are unchanged.
