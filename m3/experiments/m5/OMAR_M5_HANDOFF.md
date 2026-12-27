# M5 Failure Labels Handoff — Omar

## Purpose
Provide reviewed, fault-revealing pytest node IDs for the five fixes. These labels are the ground-truth input for M3's fault-revealing recall evaluation.

## Required output
Fill `fault_labels.template.json` and save the completed file as:

`experiments/m5/fault_labels.json`

For every test that genuinely revealed the corresponding fault/regression, add one entry:

```json
{
  "base_commit": "<40-character base SHA>",
  "head_commit": "<40-character head SHA>",
  "test_id": "tests/test_module.py::TestClass::test_name"
}
```

Set `approved_by` to Omar's agreed name/identifier only after reviewing the labels.

## Revision pairs
Use the exact revision pairs in `fix_revisions_for_omar.json`. Do not substitute branch names, shortened SHAs, or another revision.

- **fix-5619**\n  - Base: `ca3def85254274624c2e3909c9e36f832bb0cd05`\n  - Head: `e6928088181fb55872fa9013383a4834002c20bf`\n- **fix-5666**\n  - Base: `a2673740565ec4c29a265c74ea93a2e6da2db79b`\n  - Head: `4799e3405c070545855722647cbc965eb527b41e`\n- **fix-5683**\n  - Base: `4724f13b7c6e246fc015d809f14b3de605819496`\n  - Head: `cf3e0938971fc5cd0d71e7b696e86a6fb953332a`\n- **fix-5686**\n  - Base: `57482969ff77a50188f7e29030bf5da37bcb6c5a`\n  - Head: `0b5c7a41467e4090a366afc4c2bae701e6ede31e`\n- **fix-5687**\n  - Base: `8f4a058eeb2c664ef1cc2847d3882fc4a82fe3fa`\n  - Head: `0aa7ce6926f097d06e348edf89937d3f770b37f1`\n
## Labeling rules
1. Include only tests that actually exposed/revealed the fault for that fix, based on M5's evidence.
2. Use exact pytest node IDs from the matching Head inventory. Preserve class names, parameter IDs, punctuation, and case.
3. Do not label every selected test; selection by M3/M4 is not evidence that a test revealed the fault.
4. Do not invent labels for fixes without evidence. Leave them unlabeled and report the gap.
5. Do not duplicate the same `(base_commit, head_commit, test_id)` entry.
6. Confirm each test ID belongs to the matching revision's Head inventory.
7. Set `approved_by` only after review. Until then, recall is preliminary, not official.

## How M3 consumes the file
From the repository root:

```powershell
python -m src.evaluate_selection `
  --experiment-dir experiments/m3/evaluation/20261223-011125 `
  --labels experiments/m5/fault_labels.json
```

The evaluator writes:
- `evaluation/evaluation_report.json`
- `evaluation/evaluation_summary.csv`

The report includes fault-revealing recall per fix and arm, plus exact missed fault-revealing test IDs.

## Important boundary
M5 owns the final fault labels and final evaluation metrics. M3 only consumes the reviewed labels and reports selection results. This handoff file is a template; it contains no assumed or fabricated fault labels.
