# Coverage overhead analysis

The M2 restricted Docker reference has three comparable serial runs without coverage at the pinned revision. Each run collected 796 nodes and reported 793 passes and 3 skips. The recorded suite window and surrounding runner window are reported separately. [M2 repeat reconciliation](../../m2-execution/artifacts/repeated_runs_log_v3.md).

| Timing in seconds | v3-1 | v3-2 | v3-3 | Median | Min–max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full suite without coverage, suite window | 84 | 79 | 79 | 79 | 79–84 |
| Full suite without coverage, runner window | 89 | 81 | 83 | 83 | 81–89 |

The run files under `m2-execution/artifacts/run-007` through `run-009` provide the runner timestamps and per-test records. The repeated local measurements below include full-suite coverage, export, storage, retrieval, selector analysis, selected execution, and end-to-end costs. Retained coverage exports establish mapping counts and do not establish durations. The new collector captures collection, coverage-run and export windows separately.

Use repeated paired runs with the same M2 image, revision, restrictions, worker count, test phase and timing boundaries. Store and retrieve a fresh ID in each cold replicate and distinguish retrieval from selector analysis. Time each selected run and record its outcomes. Report median and min–max for each stage and for the measured paired total. For a warm selector run, include retrieval, analysis and selected execution every time. For reuse across `N` selections, allocate shared setup, collection, export and initial storage over `N` and include the per-selection costs before comparing against repeated full runs. The first-use total includes all those shared costs.

## Local M2-image measurements

The serial timing runner uses the existing M2 image ID, the full 796-node phase, the leader-confirmed source scope, and the same Docker CPU and memory limits in all repetitions. The host is Apple Silicon and runs this AMD64 image under Colima with Rosetta. The same-revision `src/black/mode.py` scenario uses the approved-scope file coverage and eight mandatory fallbacks.

Each replicate collects a fresh snapshot, stores it in a fresh local store, retrieves it with compatible validation, and executes the exported node IDs. The evidence summary reconciles the exact unfiltered and selected JUnit node IDs and outcomes against M2’s full reference. The reference run contains 796 nodes; the selected run contains 541. Cold timing includes the instrumented collection pipeline and snapshot save. Warm timing includes retrieval, selector analysis, and execution. Both use Docker wall time for test execution, and the component coverage and export timings are reported separately. Shared collection and storage are measured once per snapshot.

```bash
python measure_overhead.py NEW_TIMING_DIRECTORY --repeats 3
python summarize_overhead.py NEW_TIMING_DIRECTORY overhead-evidence
```

[Paired timing observations](overhead-evidence/paired-timings.csv)

## Verified repeated results

| Operation, seconds | Run 1 | Run 2 | Run 3 | Median | Min–max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full suite without coverage, Docker wall | 63.130 | 62.913 | 69.698 | 63.130 | 62.913–69.698 |
| Collection-only invocation | 2.147 | 2.350 | 2.552 | 2.350 | 2.147–2.552 |
| Full suite with coverage, pytest invocation | 288.467 | 284.595 | 298.438 | 288.467 | 284.595–298.438 |
| Coverage export and mapping | 32.693 | 31.676 | 30.616 | 31.676 | 30.616–32.693 |
| Complete collection pipeline, Docker wall | 326.017 | 321.247 | 334.175 | 326.017 | 321.247–334.175 |
| Snapshot save | 0.228 | 0.203 | 0.215 | 0.215 | 0.203–0.228 |
| Snapshot retrieval and compatible validation | 0.077 | 0.076 | 0.085 | 0.077 | 0.076–0.085 |
| Selector analysis | 0.007 | 0.004 | 0.005 | 0.005 | 0.004–0.007 |
| Selected-test execution, Docker wall | 59.358 | 62.551 | 58.191 | 59.358 | 58.191–62.551 |
| Warm end-to-end | 59.443 | 62.632 | 58.281 | 59.443 | 58.281–62.632 |
| Cold end-to-end | 385.688 | 384.081 | 392.671 | 385.688 | 384.081–392.671 |

The median full-suite Docker wall time was **63.13 s**. The median warm end-to-end time was **59.44 s**, and first use cost **385.69 s**. The paired warm savings ranged from 0.28 to 11.42 s per selection. Both exact-ID execution modes matched the expected outcomes in all three repeats. The 541-node scenario reduced the executed inventory by 32.04%.

For `N` uses of one snapshot, the amortized per-use cost is the warm time plus the collection pipeline and initial save divided by `N`. At each replicate’s observed paired rates, the estimated break-even was 89 runs in run 1, 1,144 runs in run 2, and 30 runs in run 3. These estimates assume repeated changes yield a selection with the same runtime and apply to this host and scenario. The cold and warm totals sum the explicitly measured stages. Docker daemon startup and image loading are shared setup outside these totals.
