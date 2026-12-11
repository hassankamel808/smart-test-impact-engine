# testmon benchmark

The historical selector benchmark was deferred with the M5 work. For later execution, the candidate wheel is pytest-testmon 2.4.2. Its downloaded SHA-256 matched the published value `db98c302341f6b52c87a6c23c1c0611ec2f635f93d7cf681929cde6df86f49e3`. Its requirements `pytest>=5,<10` and `coverage>=6,<8` permit the M2 versions. Keep it isolated from the M2 dependency set. Historical testmon selections and timings have not been collected. [Pinned release](https://pypi.org/project/pytest-testmon/2.4.2/).

For each M5-approved pair, run a full base suite with `pytest -p no:cacheprovider --testmon -q` using fresh state. Preserve that base state as an input for a head run with the same pytest arguments, copying it afresh for each repeat. Capture the actual selected node IDs after pytest deselection, log plugin version, mode, state checksum, commands and timing, and compare with the independently collected unfiltered head outcomes. Keep the state scoped to the pair and the verified runtime profile. [testmon usage](https://www.testmon.org/local/).

testmon records pytest test dependencies and can prioritize tests using persisted state. First-run behavior and hidden dependencies matter for interpreting selection. Our Coverage.py selector uses the project's own per-test file-hit export and explicit fallbacks. [testmon overview](https://www.testmon.org/).
