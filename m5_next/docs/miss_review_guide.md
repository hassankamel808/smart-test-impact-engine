# How to run the joint miss review with M3 (step by step)

A **miss** is a fault-revealing test (a label) that an arm did not select. You and M3 classify every miss together. M3 must not be the only person classifying misses from his own selector.

## Before you start (prerequisites)
1. Labels exist for a revision (fault-revealing tests, from the agreed oracle).
2. The arm's exact selected test IDs exist for that revision (M3 for arms C and D, M4 for A and B).
3. The reference suite (IDs and outcomes) for that revision exists (M2).
Without all three there is nothing to review. With them, `stie_metrics.py` writes `misses_prefill.csv` (one row per miss).

## Step 1 - Prefill the evidence (you, 10 minutes)
`python metrics/miss_evidence_pack.py --misses misses_prefill.csv --mapping canonical-mapping-status.csv --fix-shas fix_shas.csv --out miss_review_prefilled.csv`
It adds the footprint the selector had, the mapping status, whether the test is in the snapshot inventory, and a **suggested** category. The suggestion is only a starting point; `cause_category` stays empty.

## Step 2 - Calibration round (with M3, 1 hour, before real misses exist)
Use cases that already exist so that you agree on categories before the data matters:
- the 11 Stage D labels against the path selector (all missed; cause: the labelled tests are fixture tests whose file name does not match the changed module);
- the blackd candidate (blackd tests that no coverage selection ever picks).
Classify 5 to 10 rows each, then compare. Settle disagreements by reading the category definitions in `miss_taxonomy.md` and note the rule you agreed.

## Step 3 - Independent classification (each reviewer alone)
Each of you copies the CSV and fills `cause_category`, `supporting_evidence` and `issue_status` without seeing the other's answers. Use only the nine categories. Use `other_or_unknown` rather than guessing. Evidence = a file and line, a log, a footprint entry, a selector reason code, never a feeling.

## Step 4 - Compare and reconcile (together, 1 to 2 hours)
Merge the two files on (revision, arm, test_id). Count agreements. For each disagreement, look at the evidence once more; if you still disagree, write both categories in `supporting_evidence` and send the row to the leader. Put your names in `reviewer_m5` and `reviewer_m3` and the date in `review_date`.

## Step 5 - Decide what is open
`issue_status` = resolved if a rule or fix is agreed, open otherwise. Each category has a mitigation (taxonomy table); record which one is proposed.

## Step 6 - Report
Misses are reported **one by one** (the table is the result) with counts by cause. Never hide misses in a percentage and never drop `other_or_unknown`.

## If there are no misses
Report recall as it is, not as a success: with few labels, zero misses says little. Also review (a) tests that were selected only through the fallback and (b) tests whose footprint was missing, because they show where a miss could come from.

## Questions to settle with M3 at the first meeting
Which file format; who runs `stie_metrics.py`; how each arm's fallback is recorded; where the reason codes are defined; how blackd tests and tests added by the fix are handled; a date for steps 2 and 4.
