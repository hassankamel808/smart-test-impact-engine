# Miss taxonomy and joint review process

A **miss** is a fault-revealing test (a label) that an arm did not select. Every miss is reviewed individually by M5 and M3. M3 must not be the only person classifying misses from his own selector; both reviewers record a category, and disagreements go to the leader.

## Categories (one primary category per miss)
| Category | Meaning | Typical evidence | Mitigation to consider |
|---|---|---|---|
| untracked_or_out_of_scope | The changed file is not mapped by the selector's scope (for example `action/`, `blib2to3` under a black-only footprint) | footprint scope list; changed file path | widen scope; path rule |
| dynamic_behavior | The dependency exists only at run time: process pools, subprocesses, reflection, plugins | source shows `ProcessPoolExecutor`, `subprocess`, dynamic import | always-run rule; static rule |
| missing_or_incomplete_footprint | The test has no footprint or a partial one | empty or small footprint; test in the 62-test list | always-run; re-collect |
| unmapped_change | The changed symbol or line cannot be mapped to code the test executes | diff vs footprint lines | finer mapping |
| stale_snapshot | The footprint comes from a different revision than the change, **including a fault-revealing test that is new at head and absent from the snapshot inventory** | snapshot commit vs parent SHA; test absent from the snapshot inventory | regenerate at the parent revision; always run changed or added tests |
| dependency_or_configuration_change | The change is in dependencies, configuration or data files | changed file type | treat as global change |
| order_dependence | The test only fails after another test or in a particular order | repeat runs, order flags | exclude from labels or fix order |
| infrastructure_failure | The reference or arm run failed for infrastructure reasons | run log, exit code | rerun; never count as pass |
| other_or_unknown | None of the above, or not enough evidence | - | keep open; do not force a category |

Decision order: first check data integrity (is the label in the universe? is the run complete?), then footprint availability, then change mapping, then dynamic behavior. Record `other_or_unknown` rather than guessing.

## Required fields (see `miss_review_template.csv`)
revision, base and head SHA, changed source, test ID, arm, whether it was selected, evidence available to the selector, fallback status and reason code, cause category, supporting evidence, issue status (resolved/open), both reviewers and the review date.

## Prefilled candidates from current evidence
- Path-based selection missed all 11 Stage D labels: the labelled tests are fixture tests in `tests/test_format.py`, whose file name does not match the changed module (naming convention, `unmapped_change`).
- blackd tests: black code runs in a process pool, so coverage cannot map them to `src/black` (`dynamic_behavior`, `missing_or_incomplete_footprint`).
- Candidate (not yet a miss): blackd tests map only to `src/blackd`, so no coverage selection selects them for a change in `src/black`.
No A to D misses exist yet; `stie_metrics.py` writes `misses_prefill.csv` as soon as the arms' selected IDs are available.
