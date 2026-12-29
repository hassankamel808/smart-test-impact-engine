# Gate 2 production-source scope

The project lead confirmed that Gate 2 includes all first-party code under `src` and `action/main.py`. This includes `src/black`, `src/blackd`, and `src/blib2to3`. Measure executable Python lines for coverage hits. Changes to data files, configuration, test infrastructure, dependency metadata, and other paths without a trustworthy file footprint require conservative selection. The target test phase is the full 796-node M2 suite, including the `d` and `jupyter` optional dependencies. Preserve the Windows 693-node phase as a separate pilot.

| Mapping evidence | Treatment |
| --- | --- |
| Trusted in-scope footprint | Select the test when the changed file intersects its footprint. |
| First-party footprint outside the old `src/black` matrix | Recollect within the confirmed scope before relying on selection. |
| Subprocess, platform-specific behavior, skipped or otherwise untrusted footprint | Record the reason when known and include the test in mandatory fallback. |
| Test/support-only execution or no observed production footprint | Record the available evidence and include the test in mandatory fallback. |
| Unmapped changed file or unavailable compatible snapshot | Use the full suite. |

The expanded archived experiment omitted `src/blib2to3` and its pytest finalization did not produce phase records. Recollection inside M2’s pinned image is required for this scope.
