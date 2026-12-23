# Member 4 — Coverage baselines, dynamic selection and ML decision

Research report for the M4 deliverable. It replaces the earlier status memo. Every number links to the file it comes from. Each section states what is **completed**, **partial**, **blocked** (and on whom), or **not implemented**. Where a result doesn't exist yet, the section says so and names the evidence still needed. No missing result is filled with an assumption.

The point-by-point answer to the two leader reviews is in [experiments/m4/REVIEW-RESPONSE.md](../experiments/m4/REVIEW-RESPONSE.md).

The revision-level data was collected on **2026-12-19** in a GitHub Codespace (Linux x86_64, 2 CPUs, Docker 29.9.2), starting from branch commit `3aeed22`. Commands, exit codes and checksums are in [REPRODUCIBILITY.md](../experiments/m4/REPRODUCIBILITY.md).

---

## 1. Research objective and scope

**Objective.** Provide a reproducible, traceable dynamic (coverage-based) test-selection baseline for `psf/black`, plus the two comparison baselines (path rule and pytest-testmon), in a form M3's Hybrid selector can consume and M5 can evaluate.

**In scope for M4**

- Per-test coverage snapshots in M2's pinned image, with validation, storage and provenance.
- The coverage → test mapping, and the single definition of mandatory fallback.
- Function-level dynamic selection per historical revision pair, in the agreed Hybrid JSON format.
- Path-rule and testmon baselines on the same pairs and inventories.
- Overhead measurements.
- The revision-level data M5 needs for fault labels and miss analysis.
- The ML go/no-go decision.

**Not M4's responsibility**

- Fault-revealing labels and recall: **M5**. M4 delivers the inputs (section 10).
- Changed-symbol extraction as the authoritative source, static selection, and the Hybrid union: **M3**. M4's own function extraction is interim (section 8).
- Formal approval of scope and snapshots: **project leader** (section 2).
- Executing the final Hybrid selection: **M1/M2**.

## 2. Environment and reproducibility

| Item | Value | Source |
| --- | --- | --- |
| Repository | `psf/black` | [fix_shas.csv](../experiments/m4/stage-d-handoff/fix_shas.csv) |
| Pinned M2 image | `black-ref:0aa7ce6`, image ID `sha256:97ad1d4c33ba11fc921bb6f0e5b6b1144459cbd07c31adf41ff5f1d6563274ef` | [IMAGE_DIGEST.txt](../m2-execution/docker/IMAGE_DIGEST.txt) |
| Image archive SHA-256 | `c4616f494c46054a75b7e1b24fb58c17691b05107e0159db048e409a8714eab4` | [canonical-environment-manifest.json](../experiments/m4/canonical-environment-manifest.json) |
| Python, pytest, Coverage.py | 3.12.16, 9.2.0, 7.17.3 (hash-locked by M2) | same |
| pytest-testmon | 2.4.2, installed `--require-hashes --no-deps`, wheel SHA-256 `db98c302341f6b52c87a6c23c1c0611ec2f635f93d7cf681929cde6df86f49e3` | [testmon-requirements.txt](../experiments/m4/testmon/testmon-requirements.txt) |
| Container limits | no network, read-only root, uid 10001, all capabilities dropped, `no-new-privileges`, 2 CPUs, 2 GB, 512 pids | [run_revisions.sh](../experiments/m4/revision-pipeline/run_revisions.sh) |

**Revision images.** Each historical revision runs in an image built `FROM` the pinned image. Only `/app` is replaced with `git archive <sha>`, and Black is reinstalled editable without dependencies ([Dockerfile.revision](../experiments/m4/revision-pipeline/Dockerfile.revision)). So the base digest, Python and every locked dependency are identical across revisions. Every revision image ID is in [images.csv](../experiments/m4/revision-data/images.csv).

**Recipe control.** Before any fix is processed, the pipeline rebuilds `0aa7ce69` with the revision recipe. Its inventory must equal the canonical 796-node inventory, or the pipeline stops with exit 71. **Passed** on 2026-12-19: the rebuilt `0aa7ce69` image collected exactly the 796 canonical node IDs ([pipeline.log](../experiments/m4/revision-data/logs/pipeline.log)).

**Approval states.** These are four different states. Only the first three are M4's to establish.

| State | Canonical snapshot | Parent snapshots |
| --- | --- | --- |
| Structurally valid (schema, sizes, SHA-256) | yes | yes, each one ([pipeline.log](../experiments/m4/revision-data/logs/pipeline.log)) |
| Environment-compatible (exact external profile) | yes | same pinned image and locks. A per-commit profile is needed for the compatible check, and it is listed in the approval record |
| Technically validated by M4 (inventory = collect-only, outcomes recorded, scope) | yes | yes |
| **Formally approved for shared project use** | **pending the project leader** | **pending the project leader** |

The approval record is [decisions/m4-snapshot-approval.md](../decisions/m4-snapshot-approval.md). It lists every snapshot ID with its commit, image ID, scope, inventory and intended use. It takes effect only when the leader approves it in the pull-request review, and M4 doesn't edit it afterwards. A manifest's own claims grant no approval (section 4).

The reproduction commands, exit codes and logs are in [REPRODUCIBILITY.md](../experiments/m4/REPRODUCIBILITY.md).

## 3. Dataset and revision provenance

Five upstream Black fixes, each a single-parent commit with production and test changes. Parents come from `git show --format=%P`. Changed files are split into production, test and other ([fix_shas.csv](../experiments/m4/stage-d-handoff/fix_shas.csv), [m5-revision-candidates.md](../experiments/m4/m5-revision-candidates.md)).

| Fix | Parent → head | Production files changed | Parent tests | Head tests | New at head | Deleted |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| fix-5687 | `8f4a058e` → `0aa7ce69` | `src/black/strings.py` | 787 | 796 | 9 | 0 |
| fix-5619 | `ca3def85` → `e6928088` | `src/black/__init__.py`, `linegen.py`, `mode.py` | 784 | 786 | 2 | 0 |
| fix-5666 | `a2673740` → `4799e340` | `src/black/trans.py` | 784 | 784 | 0 | 0 |
| fix-5683 | `4724f13b` → `cf3e0938` | `src/black/__init__.py` | 782 | 783 | 1 | 0 |
| fix-5686 | `57482969` → `0b5c7a41` | `src/black/lines.py` | 781 | 782 | 1 | 0 |

The full SHAs are in `fix_shas.csv`. The "new at head" and "deleted" counts come from comparing the two collect-only inventories (`<fix>.provenance.json`). Inventory sizes differ between revisions, which is why no single 796-node inventory can stand in for the historical ones.

Inventories are collect-only node IDs from each revision's own image ([inventories/](../experiments/m4/revision-data/inventories/)).

The shared data inventory [shared-data-inventory.csv](../experiments/m4/shared-data-inventory.csv) is a **single-revision stability inventory** at `0aa7ce69`: 796 nodes with repeated M2 outcomes. It is not the cross-revision evaluation dataset. The cross-revision data is the per-revision files in `revision-data/` (section 10).

## 4. Coverage collection methodology

- Coverage.py's API runs inside a pytest plugin ([collect_snapshot.py](../experiments/m4/collect_snapshot.py)) with dynamic contexts per test. There's no pytest-cov. `source = src, action`, and the export filters to the approved scope `src/**` and `action/main.py`.
- One full suite under coverage per revision, serially (1 worker), with the restrictions in section 2. The collector checks that the executed node IDs equal that revision's collect-only inventory.
- Raw SQLite is written on container-local storage, then exported to per-test line coverage, a file matrix and phase results.
- **v2 manifest.** Commit, environment, commands, configuration and six artifacts, each with byte length and SHA-256 ([coverage-snapshot-schema.json](../experiments/m4/coverage-snapshot-schema.json)). The snapshot ID is the SHA-256 of the canonical manifest JSON.
- **Validation** ([validate_snapshot.py](../experiments/m4/validate_snapshot.py)): Draft 2020-12 schema with format checks, duplicate-key rejection, unsupported-version rejection, path-traversal, symlink and regular-file checks, and size and hash checks. Compatible mode adds an exact external environment profile. Strict mode adds the M2 image pin and an external approval list.
- **Storage** ([snapshot_store.py](../experiments/m4/snapshot_store.py)): key `owner/repository/commit/snapshot_id`. Source and staged copy are both validated, then published atomically. Duplicate IDs fail.
- **Approval is external.** The trusted profile with `approved_snapshot_ids` is passed by the caller (`--expected-profile`). It is never read from the snapshot. The project copy is [canonical-environment-manifest.json](../experiments/m4/canonical-environment-manifest.json), and it changes only through a reviewed pull request that also updates the approval record. A snapshot whose own manifest claims approval is still rejected unless the caller's profile lists its ID.

**Earlier experiments are separate datasets.** They differ in scope or collection conditions, so they aren't versions of one dataset.

| Experiment | Scope measured | Collected | Mapped | Fallback | Collection condition | Status |
| --- | --- | ---: | ---: | ---: | --- | --- |
| coverage-004 | `src/black` only | 796 | 730 | 66 | M2 image, clean phase results | Superseded diagnostic |
| coverage-005 | `src/black`, `src/blackd`, `action`; **not** `src/blib2to3` | 796 | 786 | 10 | finalization warning, no clean phase results | Superseded diagnostic |
| Canonical `da716257…` | `src/**` and `action/main.py` (approved scope) | 796 | 788 | 8 | M2 image, clean phase results, outcomes equal M2's | Canonical at `0aa7ce69` |
| Windows pilot | `src/black`, 693-node phase | 693 | 619 | 74 | Windows host, different inventory | Separate pilot, not used |

The step from 730 to 786 is the scope widening: 56 footprints in `blackd` and `action`. The step from 786 to 788 adds `src/blib2to3`, which covers the two tokenizer tests. The remaining 8 are untrusted by cause (subprocess, Windows-only branch, docs or optional-config check), not by scope ([coverage-mapping-audit.md](../experiments/m4/coverage-mapping-audit.md), [DOCKER-EXPERIMENT-REPORT.md](../experiments/m4/DOCKER-EXPERIMENT-REPORT.md)).

## 5. Coverage mapping and fallback policy

There is one implementation: [mapping.py](../experiments/m4/mapping.py). A test is in **mandatory fallback** when it is in the documented untrusted list, or when it has no recorded in-scope lines. The canonical audit, the timing runner, the file-level selector, the function-level selector and the revision pipeline all call it, or read the `mapping-status.csv` it writes. No other code defines the set. Each snapshot directory carries its own `mapping-status.csv` with a reason per fallback test.

| Snapshot | Commit | Tests | Mapped | Mandatory fallback |
| --- | --- | ---: | ---: | ---: |
| canonical `da716257…` | `0aa7ce69` | 796 | 788 | 8 |
| `d5eb7d06…` | `8f4a058e` (fix-5687 parent) | 787 | 780 | 7 |
| `880f5587…` | `ca3def85` (fix-5619 parent) | 784 | 777 | 7 |
| `41f2cda0…` | `a2673740` (fix-5666 parent) | 784 | 777 | 7 |
| `3df0df03…` | `4724f13b` (fix-5683 parent) | 782 | 775 | 7 |
| `0d4717fb…` | `57482969` (fix-5686 parent) | 781 | 774 | 7 |

All parents share the same 7 untrusted tests. The canonical eighth, `test_docstring_with_custom_doctest_option` (subprocess), is added by fix-5687 itself, so it doesn't exist at any parent. Every fallback reason is in that snapshot's `mapping-status.csv`.

**Selection size, not effectiveness.** The canonical `mode.py` scenario selects 541 of 796 tests (533 direct hits plus 8 fallback), a **32.04% reduction in test count**. That is a selection-size result at one revision. It is not evidence of recall or fault detection, which needs M5's labels (section 10).

## 6. Path baseline methodology

The rule is frozen and documented, and it was not changed after seeing results. For each changed **in-scope production file** (`src/**.py` or `action/main.py`) with stem `s`, select every test in `tests/test_s.py` from the **same inventory** the coverage selector uses. If any such file lacks a collected matching module, or there is no production change, select the full suite. Docs and `CHANGES.md` are out of scope. Changed tests and fixtures are listed separately in `fix_shas.csv`.

This is intentionally the simplest file-name baseline. A richer source-to-test map (for example M3's `path_test_map.json`) would be a different baseline with its own version. It isn't used here, so that the comparison stays fixed. The same rule is applied to all five pairs, against each pair's own revision inventory ([build_stage_d_handoff.py](../experiments/m4/build_stage_d_handoff.py)).

As a result, only `fix-5666` (`trans.py` → `tests/test_trans.py`) avoids the full suite. The baseline is weak for this dataset, and the report says so instead of adjusting it.

## 7. testmon methodology and results

- `pytest-testmon==2.4.2`, hash-locked, added as a layer on each revision image ([testmon/Dockerfile](../experiments/m4/testmon/Dockerfile)). Every revision image reports the same Black version, because testmon treats a version change as a new environment and would rerun everything.
- **Fresh state at the parent:** a full run from an empty `.testmondata`.
- **Update state at the head:** a fresh copy of that parent state, with its SHA-256 recorded, then `pytest --testmon` at the head.
- The IDs that actually ran after testmon's deselection are recorded by a pytest hook ([record_items.py](../experiments/m4/revision-pipeline/record_items.py)), together with JUnit, the log, the exit status and the wall time.
- Same image limits as the coverage runs. There are three independent runs per pair, each from a fresh parent state.

**Status: completed (three runs per pair).** The table shows run 1, from the Codespace. Runs 2 and 3 were made on 2026-12-22 on a second host ([testmon-repeats/](../experiments/m4/testmon-repeats/README.md)). For all five pairs they ran exactly the same test IDs as run 1, at the parent and at the head, with exit code 0.

| Fix | Parent run, fresh state: tests run / wall s | Head run, update state: tests selected / wall s | Exit codes | Parent state SHA-256 (prefix) |
| --- | --- | --- | --- | --- |
| fix-5687 | 787 / 270.1 | 249 / 31.9 | 0, 0 | `bbbc27b0b3e7d6f2` |
| fix-5619 | 784 / 251.0 | 535 / 244.1 | 0, 0 | `79bcafe28caa4e11` |
| fix-5666 | 784 / 250.5 | 31 / 29.8 | 0, 0 | `ba39897a3acffcae` |
| fix-5683 | 782 / 254.8 | 103 / 3.0 | 0, 0 | `0fd1039ecf863749` |
| fix-5686 | 781 / 260.0 | 277 / 229.8 | 0, 0 | `19895235d2d7e19a` |

The exact IDs are in [selected-tests-testmon.csv](../experiments/m4/stage-d-handoff/selected-tests-testmon.csv). The raw runs are in [revision-data/testmon/](../experiments/m4/revision-data/testmon/). testmon's own tracing makes its runs slower than a plain run on this host: a 535-test head run took 244 s, against 66 s for the plain 786-test full suite.

## 8. Dynamic (function-level) selection methodology

Implementation: [dynamic_selection.py](../experiments/m4/dynamic_selection.py). The format and change handling are in [dynamic-selection/README.md](../experiments/m4/dynamic-selection/README.md).

1. Changes come from `git diff --name-status -M base head`, so adds, deletes, renames and modifications are explicit.
2. For a modified production file, removed lines map to their innermost function in the base AST, and added lines in the head AST. Decorator and `def` lines belong to the enclosing scope.
3. Each changed function is located in the **parent snapshot's** revision. A test is selected when its recorded lines hit that function's body (`COVERED_CHANGED_CODE`).
4. File-level coverage (`COVERED_CHANGED_FILE`) applies to a change outside any function body, a function absent from the snapshot, or a deleted file. An added file, or one absent from the snapshot, forces the full suite (`FULL_SUITE_FALLBACK`).
5. Changed tests are handled explicitly against the head inventory:

   | Case | Rule |
   | --- | --- |
   | Changed or added test module | every test in that module (`CHANGED_TEST_FILE`) |
   | Changed or added fixture under `tests/data/` | tests parametrised with that fixture (`CHANGED_TEST_DATA`), otherwise the full suite |
   | Test present at head but not at base | selected (`NEW_TEST_AT_HEAD`) |
   | Test deleted by the fix | recorded in provenance, not selectable at head |
   | Renamed test | appears as deleted plus new at head, so it is selected |
   | Other test infrastructure (conftest, helpers) | full suite |

6. That revision's mandatory-fallback tests are always added (`NO_TRUSTED_FOOTPRINT`).
7. `selection_status` is `complete` only when the snapshot is at the base, the head inventory is known, and every fixture resolved. Otherwise it is `partial`, with structured `partial_reasons`.

**Per-test evidence.** `<fix>.trace.json` gives, for every selected test, its reason and all its evidence. For `COVERED_CHANGED_CODE` that is the source file, the qualified function, the snapshot span, the changed base and head lines, and the covered lines inside the body. `<fix>.provenance.json` gives the snapshot ID, commit, image digest and scope, and the SHA-256 of every inventory used. [validate_dynamic_selection.py](../experiments/m4/validate_dynamic_selection.py) checks the schema, counts, uniqueness, inventory membership, and agreement between trace and provenance.

**Edge cases.** These are tested on synthetic Git repositories ([dynamic-selection-tests](../experiments/m4/dynamic-selection-tests/test_dynamic_selection.py)): added, deleted and renamed source files; a fix that modifies a test file and adds a test; fixtures; and deleted tests.

**M3/M4 boundary.** M3 is the authoritative source of changed symbols. M4's extraction is interim and stays only until M3 exports `changed_symbols.json` ([contracts/m3-m4-hybrid-contract.md](../contracts/m3-m4-hybrid-contract.md)). M3 has not yet signed the contract (**blocked on M3**).

**Status: completed for all five pairs, `selection_status: complete`, coverage from each fix's own parent.**

| Fix | Head tests | Selected | Changed code | Changed file | Changed test module | Changed fixture | No trusted footprint | Changed functions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| fix-5687 | 796 | 253 | 17 | 0 | 228 | 4 | 4 | `strings.py:fix_multiline_docstring` |
| fix-5619 | 786 | 542 | 506 | 27 | 0 | 2 | 7 | `__init__.py:_format_str_once`, `__init__.py:get_features_used`, `linegen.py:maybe_make_parens_invisible_in_atom`; `mode.py` file-level |
| fix-5666 | 784 | 38 | 31 | 0 | 0 | 0 | 7 | `trans.py:StringParenStripper.do_match` |
| fix-5683 | 783 | 110 | 90 | 0 | 13 | 0 | 7 | `__init__.py:format_cell` |
| fix-5686 | 782 | 284 | 276 | 0 | 0 | 1 | 7 | `lines.py:can_omit_invisible_parens` |

The counts are by first reason, from [summary.csv](../experiments/m4/dynamic-selection/summary.csv). A test keeps its first reason, so the 9 new tests in fix-5687 are counted under changed test module or fixture. They are still listed under `new_tests_at_head` in the provenance file. `validate_dynamic_selection.py` passes 5/5, including the provenance schema.

## 9. Historical evaluation design and results

**Design.** All three selectors (path, coverage, testmon) use the same five revision pairs, the same per-revision inventories and the same pinned environment, with a full-suite run at each head as the reference. The per-pair comparison is [selection-summary.csv](../experiments/m4/stage-d-handoff/selection-summary.csv).

**Status: completed for selection size and overlap. Recall is blocked on M5 (section 10).**

| Fix | Head tests | Path rule | Coverage, file-level + fallback | Coverage, function-level (M4 dynamic) | testmon | testmon ⊆ M4 dynamic? |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| fix-5687 | 796 | 796 (full suite) | 488 | 253 | 249 | yes; M4 adds 4 fallback tests |
| fix-5619 | 786 | 786 (full suite) | 627 | 542 | 535 | yes; M4 adds 7 fallback tests |
| fix-5666 | 784 | 2 | 485 | 38 | 31 | yes; M4 adds 7 fallback tests |
| fix-5683 | 783 | 783 (full suite) | 613 | 110 | 103 | yes; M4 adds 7 fallback tests |
| fix-5686 | 782 | 782 (full suite) | 497 | 284 | 277 | yes; M4 adds 7 fallback tests |

What this shows:

- Function-level selection is much narrower than file-level selection, for example 38 against 485 for fix-5666.
- On all five pairs, every test testmon selected is also in M4's function-level set, and M4's only extra tests are its mandatory fallback tests. The two methods were built independently and agree closely. This is a consistency check, **not** evidence of fault detection.
- The path rule falls back to the full suite on 4 of 5 pairs.

## 10. Fault-recall and miss analysis

**Blocked on M5.** Recall needs approved fault-revealing labels for each pair, and M4 doesn't create them. M4 delivers these inputs for each pair:

- parent and head inventories
- parent full-suite outcomes, in each snapshot's `test-results.json`
- head full-suite outcomes ([full-suite/](../experiments/m4/revision-data/full-suite/))
- new, deleted and changed tests (provenance)
- the exact selected IDs for every selector

Once M5 approves the labels, a test counts as **missed** when it is labelled fault-revealing and absent from a selector's set. The miss list per selector is then a direct join on node ID.

**Full-suite outcomes, delivered:**

| Fix | Parent, under coverage | Head, plain full suite | Head wall s |
| --- | --- | --- | ---: |
| fix-5687 | 784 passed, 3 skipped | 793 passed, 0 failed, 3 skipped | 66.6 |
| fix-5619 | 781 passed, 3 skipped | 783 passed, 0 failed, 3 skipped | 66.0 |
| fix-5666 | 781 passed, 3 skipped | 781 passed, 0 failed, 3 skipped | 65.0 |
| fix-5683 | 779 passed, 3 skipped | 780 passed, 0 failed, 3 skipped | 64.7 |
| fix-5686 | 778 passed, 3 skipped | 779 passed, 0 failed, 3 skipped | 68.0 |

**Every suite passes at both revisions of every pair.** So no test fails "naturally", and fault-revealing labels cannot be read off these runs. A label needs an oracle, for example the fix's new or changed tests run against the parent's source. Choosing and approving that oracle is M5's decision ([m5-revision-candidates.md](../experiments/m4/m5-revision-candidates.md)). M4 can run it in the same images once it is approved.

`shared-data-inventory.csv` keeps `fault_revealing_label` and `label_provenance` empty until M5 fills them.

## 11. Overhead and performance analysis

The measurements are from [coverage-overhead-analysis.md](../experiments/m4/coverage-overhead-analysis.md) and [paired-timings.csv](../experiments/m4/overhead-evidence/paired-timings.csv).

**Conditions**

- Three serial repetitions on one host: Apple Silicon running the AMD64 M2 image under Colima with Rosetta.
- Same image, container limits and worker count every time.
- Each repetition collected a fresh snapshot into a fresh store, so the cold path is genuinely cold.
- The warm path is retrieval, analysis and selected execution.
- Selected and full-suite runs used the same restrictions and Docker wall-time boundaries.
- The commands are in that file, and the raw logs are in `overhead-evidence/repeat-0N/`.

**Results, kept as separate claims**

1. **Selection size:** 32.04% fewer tests in the demonstrated `mode.py` scenario (541/796).
2. **Selector computation:** about 5 ms. Retrieval and validation take about 0.08 s.
3. **Coverage collection:** about 326 s for the instrumented pipeline, against about 63 s for the plain full suite, roughly 5×.
4. **Wall-clock:** the warm end-to-end median is 59.44 s, against 63.13 s for the full suite. The savings range from 0.28 to 11.42 s, which is limited and variable. Cold first use costs 385.69 s.

**There is no general claim that M4 makes testing faster.** These are preliminary measurements: three repetitions, one host, one scenario.

**Codespace measurements, 2026-12-19.** These are single runs on 2 CPUs, a different host from the measurements above, so they are not combined with them.

| Operation | Range, s |
| --- | --- |
| Parent snapshot (full suite under coverage, 781–787 tests) | 300–307 |
| Plain full suite at head (782–796 tests) | 64.7–68.0 |
| testmon fresh full run at parent | 250.5–270.1 |
| testmon head run (31–535 tests selected) | 3.0–244.1 |
| Integration-demo execution of the Hybrid set (435 node IDs) | 55 |

These confirm the earlier pattern: coverage collection costs about 4.5–5× a plain full suite. The wall-clock benefit of a selection depends on how many tests it removes and on the per-test cost of the tests that remain.

## 12. Limitations, ML decision, conclusions and next steps

**Limitations**

- Five pairs are enough for a baseline comparison, not for statistical claims.
- There are three testmon runs per pair. They agree exactly, but three runs can't rule out rare variation.
- Timings come from two different hosts and are reported separately.
- The path rule is intentionally weak.
- M4's changed-function extraction is interim until M3 provides symbols.
- Coverage can't observe subprocess or platform-specific execution. Those tests are kept by fallback.
- **Cached functions.** Black caches some functions with `lru_cache` (for example `list_comments` and `char_width`). In a single-process run, only the test that fills the cache records the function's body, so coverage alone could select too few tests. The selector therefore selects the full suite when a change touches a cached function or a production function it calls by name, in any module. Import aliases, callbacks and dynamic dispatch are not followed, so a relevant test can still be missed there. **No general soundness is claimed for that case: run the full suite where the risk applies.** None of the five fixes triggers this rule.
- **Coverage rows vary between collections.** Recollecting the parent snapshots on a second host changed about 0.09% of per-test coverage rows ([REPRODUCIBILITY.md](../experiments/m4/REPRODUCIBILITY.md), section 4a). The five dynamic selections were byte-identical. That result is not generalised to other selectors or revisions.
- **Image lineage.** The base image ID in `images.csv` was recorded, not verified, when the original snapshots were collected. The pipeline now verifies it, and the second host's images pass, but the original Codespace images were not re-examined.
- There are no labels yet, so no recall is reported.

**ML decision: no-go for supervised training in this phase** ([ml-go-no-go.md](../experiments/m4/ml-go-no-go.md)). There is one independent reference revision with repeated runs, plus five historical pairs without approved labels. Repeated executions aren't independent changes, and unapproved labels can't support a supervised evaluation. Reconsider only when all of these hold:

1. A substantially larger set of independent, time-ordered revisions with reproducible base and head full-suite outcomes.
2. M5-approved fault labels with provenance and timestamps.
3. Enough positive examples to hold out a test set.
4. A chronological split, with related revisions kept on one side of it.
5. Features available before selection, using snapshots from that point in time.
6. A comparison against the frozen rule-based Hybrid at the same recall or runtime budget.

**Conclusions**

1. **The historical-validity gap from review 1 is closed for all five pairs.** Each selection now uses coverage collected at that fix's own parent, in an image derived from the pinned M2 image, against that revision's own inventory. The recipe control reproduces the canonical inventory, and every output is `complete`, traceable per test, and validated.
2. Function-level selection is much narrower than file-level selection, and it agrees closely with an independent tool (testmon) on these five pairs.
3. **No effectiveness claim is made.** Every suite passes at every revision, so recall needs M5's oracle and labels. Performance claims stay as stated in section 11.
4. **Integration.** M3 accepts M4's output for the same pair and the union is correct. Three things must change on M3's side before the Hybrid output can go to execution:
   - its static IDs must use pytest node IDs, and its analysis must be run on the historical revision itself
   - it must carry M4's fallback and provenance
   - it must decide what Arm C does with a partial M4 input when the static input is missing

**Next steps**

| Item | Owner | Needed |
| --- | --- | --- |
| Approve the scope and snapshot IDs | Project leader | approve [m4-snapshot-approval.md](../decisions/m4-snapshot-approval.md) in the PR review |
| Sign the M3/M4 contract; export `changed_symbols.json`; carry M4's status, fallback and provenance into `hybrid_results.json`; keep pytest node IDs and relative paths | M3 | [contract](../contracts/m3-m4-hybrid-contract.md), [integration findings](../experiments/m4/integration-demo/README.md) |
| Fault labels and the recall and miss analysis | M5 | the section 10 inputs |
