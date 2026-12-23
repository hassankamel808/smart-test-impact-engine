# M5 labels for the shared data inventory

A fault-revealing label belongs to a **(revision, test) pair**, so it cannot be one column on an inventory that has one revision (the pinned commit, 796 rows). M5 therefore delivers labels as a long table keyed by `revision_id` + `test_id`; the inventory can join on it.

| Column | Meaning |
|---|---|
| revision_id, head_sha, base_sha | the change the label belongs to |
| test_id | pytest node ID (checked against the 796-test inventory) |
| fault_revealing_label | `yes` (only labelled tests are listed; absence means "not labelled", not "no") |
| label_status | `pilot_single_replay_not_repeated` (today) / `canonical_3_repeats` (target) / `supplementary_separate_protocol` (BugsInPy) |
| label_method, environment, repeats | how and where it was produced |
| buggy_outcome, fixed_outcome | the two outcomes behind the label |
| evidence_files | the XML, patch and case files that support it |
| in_m4_inventory, in_m4_revision_set | ID and revision matching checks |

Today there are **no canonical labels**. The Stage D labels (11 pairs, 8 changes) come from one Windows replay each. BugsInPy labels (10) belong to a separate benchmark with older Black versions. Canonical labels need the agreed revision set (L-7), the oracle approval (L-8) and M2's runs.
Suggested values for the existing inventory columns until then: `fault_revealing_label` = `not_labelled`, `label_provenance` = `none yet; see m5_labels_pilot.csv`.
