# Verification of exact commits

Each folder is one run of [../verify_head.sh](../verify_head.sh) on a clean clone from GitHub, checked out at that commit, unless its row says otherwise. The commits `960ffec` and `1bbf2cc` (latest-code) are on the branch `m4-review-response`. `environment.txt` gives the full SHA, date, host and versions. `summary.csv` gives each command and its exit code. Every `.log` ends with its exit code.

| Folder | What it covers |
| --- | --- |
| [960ffec/](960ffec/) | The commit the leader reviewed: 20 selector tests, 19 snapshot contract tests, validator 5/5, 169 + 81 checksums, and regenerated selections identical to the committed ones. Every check exited 0. The script itself was added later and was run from outside that clone. |
| [latest-code/](latest-code/) | The same checks on the commit that contains the latest code: 23 selector tests and 19 snapshot contract tests. The commit that adds these logs changes only this folder. |
| [5c6b3a3/](5c6b3a3/) | The final `m4_final` code: 26 selector tests, 41 pair-pipeline tests (2 skipped), 19 snapshot contract tests, validator 5/5, 169 + 81 checksums, and regenerated selections identical to the committed ones. Every check exited 0. The clone was made from the local repository, because the commit was not on GitHub yet. The 2 skipped tests need pytest and Coverage.py, or Python 3.11+, which this Python 3.10 environment does not have. The commit that adds these logs changes only this folder. |

[image-lineage-second-host.csv](image-lineage-second-host.csv) is the output of [verify_lineage.sh](../revision-pipeline/verify_lineage.sh) for the 10 revision images on the second host.

Host for all of these: Windows 10 laptop, WSL 2.
