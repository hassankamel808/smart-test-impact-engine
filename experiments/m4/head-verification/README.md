# Verification of exact commits

Each folder is one run of [../verify_head.sh](../verify_head.sh) on a clean clone from GitHub, checked out at that commit. `environment.txt` gives the full SHA, date, host and versions. `summary.csv` gives each command and its exit code. Every `.log` ends with its exit code.

| Folder | What it covers |
| --- | --- |
| [960ffec/](960ffec/) | The commit the leader reviewed: 20 selector tests, 19 snapshot contract tests, validator 5/5, 169 + 81 checksums, and regenerated selections identical to the committed ones. Every check exited 0. The script itself was added later and was run from outside that clone. |
| [latest-code/](latest-code/) | The same checks on the commit that contains the latest code: 23 selector tests and 19 snapshot contract tests. The commit that adds these logs changes only this folder. |

[image-lineage-second-host.csv](image-lineage-second-host.csv) is the output of [verify_lineage.sh](../revision-pipeline/verify_lineage.sh) for the 10 revision images on the second host.

Host for all of these: Windows 10 laptop, WSL 2.
