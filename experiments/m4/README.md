# Member 4: coverage baselines and dynamic test selection

This folder holds M4's test-selection results for `psf/black`, the evidence behind them, and the pipeline that produces both. The research report is [research/member-4-baselines-ml.md](../../research/member-4-baselines-ml.md).

## Final results

| Folder | What it is | Used by |
| --- | --- | --- |
| [dynamic-selection/](dynamic-selection/README.md) | Function-level selection for the five fixes: the official M4 input for the Hybrid arms | M3, M5 |
| [stage-d-handoff/](stage-d-handoff/README.md) | Fix and parent SHAs, and the path, Coverage.py and testmon baselines | M5 |
| [revision-data/](revision-data/) | The five frozen parent snapshots, the inventories, testmon runs and full-suite runs | M3, M5 |
| [overhead-evidence/](overhead-evidence/) | Coverage overhead measurements, explained in [coverage-overhead-analysis.md](coverage-overhead-analysis.md) | M5 |

Don't rename these folders or edit their files: M3 and M5 read these paths, and the snapshots are frozen for approval ([decision](../../decisions/m4-snapshot-approval.md)).

## Run it

| Task | Command (from the repository root) |
| --- | --- |
| Select tests for a new base/head pair, Black or another Python/pytest project | `python3 experiments/m4/revision-pipeline/run_revision.py --repo CLONE --base SHA --commit SHA` |
| Check everything at one commit | `bash experiments/m4/verify_head.sh CLEAN_CLONE BLACK_CLONE NEW_OUTPUT_DIRECTORY` |

The first needs Docker; see [revision-pipeline/README.md](revision-pipeline/README.md) for requirements and limits. [REPRODUCIBILITY.md](REPRODUCIBILITY.md) has the full commands and how to get the pinned image.

## Everything else

| Item | Purpose |
| --- | --- |
| `revision-pipeline/`, `dynamic_selection.py`, `build_stage_d_handoff.py`, `mapping.py`, `collect_snapshot.py`, `project_coverage.py`, `validate_*.py` | The pipeline |
| `dynamic-selection-tests/`, `snapshot-contract-tests/`, `revision-pipeline/tests/` | Automated tests |
| [head-verification/](head-verification/README.md) | Logs of `verify_head.sh` on exact commits |
| [testmon-repeats/](testmon-repeats/README.md) | Repeated testmon runs, showing its variability |
| `canonical-*` | The reference snapshot at `0aa7ce69` and its audit |
| [integration-demo/](integration-demo/README.md) | M3/M4 demonstration. It used an **older M3 version** (`129012a`) and must be rerun on M3's final code |
| [SNAPSHOT-VALIDITY-POLICY.md](SNAPSHOT-VALIDITY-POLICY.md), [production-source-scope.md](production-source-scope.md) | Rules for snapshots and measured source |
| [REVIEW-RESPONSE.md](REVIEW-RESPONSE.md), [ml-go-no-go.md](ml-go-no-go.md) | Answers to the leader reviews, and the ML decision |

## Older work

Superseded experiments (`runs/coverage-003` to `005` and their scripts) and the full commit history are on the branch `m4-review-response`. Documents here cite commits from that branch, so keep it.
