# testmon repeats

Two extra testmon runs for each of the five fix pairs, made on 2026-12-22. Run 1 is in [../revision-data/testmon/](../revision-data/testmon/).

**Result: every repeat ran exactly the same test IDs as run 1**, at the parent (fresh state) and at the head (copied state). All 20 runs exited 0. See [summary.csv](summary.csv).

- **Method:** the unchanged `revision-pipeline/run_revisions.sh` from `3252678`, with `M4_REVISION_DATA` set to a folder that already held the committed inventories and snapshots. The pipeline skips finished steps, so only the testmon steps ran. Each repeat started from an empty testmon state.
- **Host:** Windows 10 laptop (Intel i7-8550U), Docker Engine 29.10.2 in WSL 2. The container limits are the same as for run 1.
- **Timings are not comparable with run 1.** The host is different, and both repeats ran at the same time. Use these runs for selection stability only.
- **Files per run:** `selected-ids.txt`, `run.json`, `pytest.log` and `junit.xml`. The `.testmondata` state files are not included. Check the files with `sha256sum -c SHA256SUMS` from this folder; it does not cover this README.
