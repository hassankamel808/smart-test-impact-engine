# Experimental protocol for arms A to D (DRAFT; thresholds not preregistered)

## 1. Question
Does adding static evidence to coverage-based test selection (and adding a conservative fallback) reduce the tests that must run **without losing fault-revealing tests**, and at what end-to-end cost?

## 2. Arms
| Arm | Evidence | Fallback | Role |
|---|---|---|---|
| A | coverage only | off | offline/shadow ablation; never enforces a skip |
| B | coverage only | on | candidate for enforced use |
| C | coverage + static | off | offline/shadow ablation; never enforces a skip |
| D | coverage + static | on | candidate for enforced use |
Baselines from M4 (path-based, Coverage.py, testmon) are reported next to the arms; they are not arms.

## 3. Comparisons (paired, same revisions)
C vs A: effect of static evidence without fallback. D vs B: effect of static evidence with fallback. B vs A: effect of fallback for coverage only. D vs C: effect of fallback for the hybrid.

## 4. Conditions every arm must share
Same base/head SHAs, same test phase, same selectable universe, same canonical environment (M2's image `sha256:97ad1d4c...`, Python 3.12.16, pytest 9.2.0, Linux, serial; reference runs 007..009), the same reference run. Exact selected test IDs and the matching full-suite reference IDs must exist before any final calculation.

## 5. Ground truth
- Labels: reverse-fix replay in the canonical environment: a test is fault-revealing if it fails on the buggy tree and passes on the fixed tree, in every repeat (minimum three). Unstable tests cannot be labels (canonical unstable list: M2's runs).
- Stage D labels (11 pairs, 8 changes) are all in `tests/test_format.py` and come from the pinned commit's footprints; BugsInPy bugs (10, with a documented harness workaround) are a separate supplementary benchmark with trigger-test labels. The two are never pooled.

## 5b. Label oracle for revisions whose head adds tests (decision requested; M5 proposal)
M4's `m5-revision-candidates.md` asks M5 to approve a "common-head-test oracle". Proposal: (1) copy the head's test files and fixtures (`tests/**`) onto the base tree and change nothing else (the base source keeps the defect); (2) run this tree and the head tree in the canonical image, at least three repeats each; (3) a test is fault-revealing if it fails in every repeat on the base-plus-oracle tree and passes in every repeat on the head tree; tests failing on both are excluded; (4) record both untouched inventories and the exact overlay diff. This is the same construction as the Stage D reverse-fix replay, but run in the canonical environment. Needs the leader's approval and M2 to run it.

## 5c. Revision set (decision requested)
M4's five fixes (5619, 5666, 5683, 5686, 5687) and M5's eight Stage D cases (Windows pilot) overlap in one revision (5666). The integrated A to D comparison needs one agreed set with full-suite reference runs at each head in the canonical image. Only fix 5687's head is the pinned commit that M2 has already run.

## 5d. Tests added or changed by the fix (decision requested)
A selector working from a snapshot of another revision cannot select a test that does not exist in that snapshot. Two readings are reported side by side: recall over all labels (M04, new tests count as misses) and recall within the arm's inventory (M04b). The leader decides whether "changed or added tests always run" is part of the arms.

## 6. Procedure per revision
1. Pin the reference run (IDs, outcomes, full-suite time, repeats). 2. Collect each arm's output (selected IDs, reason codes, fallback flags, analysis time, completeness). 3. Run the selected set and measure its time (serial, same environment). 4. Compute metrics with `stie_metrics.py`. 5. Review every miss jointly with M3. 6. Record deviations.

## 7. Measurement rules
Serial runs; at least three repeats for every timing; report median and spread; keep the order of arms randomized when running them on one machine; report cold or warm cache. Coverage collection, export/storage, selector analysis, selected execution and end-to-end time are separate columns. State the amortization assumption for stored coverage state next to every end-to-end figure.

## 8. Inclusion and exclusion
A revision is excluded from a metric (not from the table) when its reference run or an arm's analysis is incomplete, or when the metric is N/A by the dictionary. Exclusions are listed with the reason. Nothing is imputed; a missing attempt is never a pass.

## 9. Analysis plan
Paired comparisons only; medians, quartiles and the sample size always shown; confidence intervals only where feasible (n >= 5, or Wilson for proportions); no significance claims with small n; per-revision tables are always published; misses are reported individually.

## 10. Thresholds and preregistration status
**Not preregistered.** No numeric acceptance threshold has been agreed. The leader must set, before the final calculation, at least: the minimum acceptable test-level and change-level recall, the maximum acceptable fallback rate, and the minimum reduction or speedup worth reporting. Until then, results are described, not judged.

## 11. Threats to validity (known now)
Label concentration in one test module; Stage D footprints taken at the pinned commit, not at each fix's parent; small n; blackd and other process-pool tests invisible to coverage; Windows-versus-canonical differences (15 tests); one machine for timings; BugsInPy depends on a workaround.

## 12. Data management
Records follow `attempt.v1.schema.json` (M2 reference runs) and `attempt.v2.schema.json` (selector arms), converted by `m2_v1_to_v2.py`. Every output states command, versions and input SHA-256. Raw files are never edited; corrections are new files.

## 12b. Sources of the baselines
Path and coverage baselines come from M4's handoff (`snapshot-provenance.json`: one canonical snapshot at the pinned commit; selections for the five fixes are a qualified pilot because the footprints are not from the parents). Stage D results computed by M5's own Windows scripts are labelled as such and are not M4's baselines.

## 13. Open items
Threshold approval (leader); M3 and M4 output formats; parent-revision coverage (M4); canonical environment approval (leader); miss-review schedule (M3).
