# Smart Test Impact Engine

## Experiment Execution Guide

This document explains how to configure, execute, and evaluate experiments in the Smart Test Impact Engine project.

It is intended for all team members working on Static Analysis, Dynamic Analysis, Hybrid Integration, and Evaluation.

---

## 1. Project Overview

The Smart Test Impact Engine is designed to reduce unnecessary test execution by selecting relevant tests based on code changes.

The system combines two main analysis approaches:

- **Static Analysis (M3):** Analyzes source code changes, symbols, dependencies, and affected tests.
- **Dynamic Analysis (M4):** Uses test coverage information to identify tests related to changed code.

The Hybrid Integration combines both approaches to produce the final selected test suite.

**Main workflow:**

```text
Code Changes
     |
     v
Static Analysis (M3)
     |
     v
Static Selected Tests
     |
     +----------------------+
     |                      |
     v                      v
Dynamic Analysis (M4)   Static Analysis (M3)
     |                      |
     v                      v
Dynamic Selected Tests  Static Selected Tests
     |                      |
     +----------+-----------+
                |
                v
       Hybrid Test Selection
                |
                v
        Fallback (if enabled)
                |
                v
       Final Selected Tests
                |
                v
       Evaluation (M5)
```

---

## 2. Experimental Arms

All four arms run through one implementation with the same base/head pair,
head inventory, coverage result and path map.

| Arm | Coverage (M4) | Static (M3) | Fallback |
|-----|---------------|-------------|----------|
| A   | ON            | OFF         | OFF      |
| B   | ON            | OFF         | ON       |
| C   | ON            | ON          | OFF      |
| D   | ON            | ON          | ON       |

Fallback (B and D) runs only when the evidence is partial, invalid or empty:

1. **Path map**, only if every changed non-test, non-documentation file is
   mapped to tests that exist in the head inventory.
2. **Full suite** (the head inventory) otherwise.

Arms without fallback are research ablations: `execution_safe` is always
`false`. A path-map result for partial evidence is also not marked safe.

Run everything (20 runs, new timestamped folder each time):

```powershell
python experiments/run_all_experiments.py --repo black
```

A single run refuses to replace a completed result unless `--overwrite` is given.
Each arm writes:

| File | Use |
|---|---|
| `hybrid_results.json` | One decision per head test, plus the `execution` block |
| `candidate_ids.txt` | Research selection. **Never execute it** |
| `selected_ids.txt` | The only list M2 may run. Absent when dispatch is refused |
| `id_reconciliation.json` | Total, unique, duplicate and unresolved IDs |

An unsafe selection is broadened to the full verified head inventory
(`--incomplete-policy full-suite`, default) or refused (`refuse`). Refusal exits
with code 3. Timeouts: `--analysis-timeout` and `--selection-timeout` (300 s).

Tests: `python -m pytest tests -q`

---

## 3. Requirements

Before running experiments, make sure you have:

- Python 3.12 (the M2 canonical version).
- Git installed.
- The project repository cloned.
- The required Python dependencies installed.
- The target source repository available locally.
- The required Dynamic Analysis results from M4.
- The Path-Based Mapping file if fallback requires it.

### Activate the Virtual Environment

From the project root:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Install the Target Repository

For the Black repository used in the current experiments:

```powershell
cd .\black
python -m pip install -e .
cd ..
```

This allows Python and pytest to collect tests from the target repository.

---

## 4. Experiment Execution

Experiments are executed through:

```powershell
python -m src.run_experiment
```

### General Command Template

```powershell
python -m src.run_experiment `
  --arm C `
  --repo ".\path\to\target-repository" `
  --base BASE_COMMIT_SHA `
  --head HEAD_COMMIT_SHA `
  --m4-file "path\to\dynamic-results.json" `
  --path-map-file "path\to\path_test_map.json" `
  --output-dir "path\to\experiment-output"
```

Replace the example values with the actual repository path, commit SHAs, input files, and output directory.

### Command Parameters

| Parameter         | Description                                                              |
| ----------------- | ------------------------------------------------------------------------ |
| `--arm`           | Selects the experimental configuration: `A`, `B`, `C` or `D`.                      |
| `--repo`          | Path to the target source repository.                                    |
| `--base`          | Commit SHA representing the base revision.                               |
| `--head`          | Commit SHA representing the changed revision.                            |
| `--m4-file`       | JSON file containing M4 Dynamic Analysis results for this revision pair. |
| `--path-map-file` | JSON file mapping source files to related test files.                    |
| `--output-dir`    | Directory used to store the experiment outputs.                          |

### Running Arm C

```powershell
--arm C
```

Runs the experiment with fallback disabled.

### Running Arm D

```powershell
--arm D
```

Runs the experiment with fallback enabled.

Run both arms using the same repository, commit pair, and input files to make the comparison meaningful.

---

## 5. Execution Workflow

When the experiment starts, the runner performs the following operations:

1. **Static Analysis:** Executes M3 Static Analysis Phases 1–4.
2. **Dynamic Results Loading:** Reads the M4 JSON results.
3. **Hybrid Selection:** Combines Static and Dynamic selected tests.
4. **Fallback Handling:** Applies the configured fallback strategy when enabled and required.
5. **Result Generation:** Saves the final Hybrid selection results.
6. **Timing:** Records the analysis time for the defined experiment scope.

Static analysis reads an export of the head commit, so the working tree is never
changed. Test IDs come from the hash-verified inventories. The runner does not execute the selected test suite as part of the selection process.

---

## 6. Output Files

The output directory contains the results generated during the experiment.

Typical Static Analysis outputs:

| File                   | Description                           |
| ---------------------- | ------------------------------------- |
| `change_report.json`   | Changed files and change information. |
| `symbol_analysis.json` | AST-based symbol analysis.            |
| `impact_report.json`   | Dependency and impact analysis.       |
| `selected_tests.json`  | Tests selected by Static Analysis.    |

Hybrid output:

| File                  | Description                                             |
| --------------------- | ------------------------------------------------------- |
| `hybrid_results.json` | Final Hybrid Selection results and experiment metadata. |

### Recommended Output Organization

```text
experiments/
├── m3/
│   └── evaluation/
│       └── FIX-ID/
│           ├── change_report.json
│           ├── symbol_analysis.json
│           ├── impact_report.json
│           ├── selected_tests.json
│           ├── arm_C/
│           │   └── hybrid_results.json
│           └── arm_D/
│               └── hybrid_results.json
│
├── m4/
│   ├── dynamic-selection/
│   └── path_test_map.json
│
└── README.md
```

The structure above is a recommended organization. Actual output filenames and locations depend on the implementation and command arguments.

---

## 7. Understanding Hybrid Results

The `hybrid_results.json` file contains the results of the Hybrid Selection process.

Important fields to inspect include:

| Field                   | Meaning                                                |
| ----------------------- | ------------------------------------------------------ |
| `selection_strategy`    | Strategy used to select tests.                         |
| `m4_selected_tests`     | Number of tests selected by Dynamic Analysis.          |
| `static_selected_tests` | Number of tests selected by Static Analysis.           |
| `final_selected_tests`  | Number of tests in the final selection.                |
| `fallback_applied`      | Whether fallback was applied.                          |
| `fallback_tier`         | Fallback level used, when applicable.                  |
| `completeness`          | Completeness status reported by the selection process. |
| `completeness_reason`   | Explanation of the completeness status.                |
| `analysis_seconds`      | Total analysis time within the defined timing scope.   |

Always inspect the actual JSON output because available fields may vary depending on the implementation version.

---

## 8. Analysis Time Measurement

For consistent evaluation, `analysis_seconds` should include:

- M3 Static Analysis Phases 1–4.
- Loading M4 Dynamic Analysis results.
- Hybrid Selection.
- Fallback processing, including required test collection.

It should exclude:

- M4 Coverage Collection.
- Actual execution of the selected tests.

This ensures that the reported time measures the analysis and test-selection process rather than test execution.

---

## 9. Experiment Comparison

For each revision pair, run both Arm C and Arm D using the same inputs.

Compare:

- Number of Dynamic selected tests.
- Number of Static selected tests.
- Final number of selected tests.
- Whether fallback was applied.
- Fallback tier.
- Completeness status.
- Analysis time.

The results can then be used by the Evaluation phase to study the trade-off between test-selection size, completeness, and analysis overhead.

**Important:** A larger selected test suite does not automatically mean better accuracy. Evaluation against the appropriate ground truth is required before drawing conclusions.

---

## 10. Important Notes

- Use the correct Base and Head commit SHAs for each revision pair.
- Use the M4 JSON file corresponding to the same revision pair.
- Keep the same inputs when comparing Arm C and Arm D.
- Do not use `summary.csv` as the M4 JSON input unless the implementation explicitly supports CSV.
- Do not confuse the Path-Based Mapping file with Function-Level Coverage Mapping.
- `pytest --collect-only` collects test information; it does not execute the tests.
- Keep experiment outputs separated by revision pair and arm.
- Do not overwrite previous experiment results unintentionally.

---

## 11. Team Responsibilities

| Member | Responsibility                                  |
| ------ | ----------------------------------------------- |
| M3     | Static Analysis and Hybrid Integration.         |
| M4     | Dynamic Analysis and Coverage Collection.       |
| M5     | Evaluation, Benchmarking, and Results Analysis. |

##
