# testmon benchmark

**Status: completed, with three runs per revision pair (2026-12-19 and 2026-12-22).** The results are in section 7 of [research/member-4-baselines-ml.md](../../research/member-4-baselines-ml.md).

## Pinning

- `pytest-testmon==2.4.2`, installed with `--require-hashes --no-deps` from [testmon/testmon-requirements.txt](testmon/testmon-requirements.txt). The wheel's SHA-256 is `db98c302341f6b52c87a6c23c1c0611ec2f635f93d7cf681929cde6df86f49e3`, matching the PyPI published value.
- The [Dockerfile](testmon/Dockerfile) asserts the installed version at build time. Each run also reads it back (`revision-data/testmon/<fix>/testmon-version.txt`).
- Its requirements (`pytest>=5,<10`, `coverage>=6,<8`) are already satisfied by the M2 image, so `--no-deps` leaves M2's dependency set unchanged.

## Procedure, per approved pair

1. Build the testmon layer on the parent's revision image and on the head's revision image. Both are derived from the pinned M2 image.
2. **Fresh state.** Run `pytest -p no:cacheprovider -p record_items --testmon -q --junitxml=…` at the parent with an empty `.testmondata`.
3. **Update state.** Copy that state, record its SHA-256 (`base-state.sha256`), and run the same command at the head.
4. The IDs that actually ran after testmon's deselection are written by [record_items.py](revision-pipeline/record_items.py) (`selected-ids.txt`), together with JUnit, the log, the exit status and the wall time (`run.json`).
5. The same container limits as the coverage runs: no network, read-only root, 2 CPUs, 2 GB.

Every revision image reports the same Black version. testmon treats a changed package version as a new environment and would otherwise rerun everything.

## Limits

- There are three runs per pair, with identical selections ([testmon-repeats/](testmon-repeats/README.md)). Three runs can't rule out rare variation.
- testmon's tracing makes its runs slower than a plain run on this host. The selection sizes are comparable across selectors; the wall times are not.
- testmon at the head reflects the fix's own test changes through its file tracking. M4's selector handles them by explicit rules. On these five pairs, every testmon selection is contained in M4's function-level selection.
