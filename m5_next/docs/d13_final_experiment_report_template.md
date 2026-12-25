# D13 — Reusable Final Experiment Report Template (with Populated Example Section)

- **Owner:** M5 (Omar Mohey) — reusable template for First-Semester (`BA011-25`) and Final Integrated Evaluation (`Step 16 / D11`)
- **Tooling:** `m5_next/metrics/stie_metrics.py` (`v1.1.0`), `m5_next/metrics/metric_dictionary.md` (`v1.1.0`), `m5_next/tools/validate_oracle_replay.py` (`v1.0.0`)

---

## PART A — REUSABLE TEMPLATE STRUCTURE

### 1. Experiment Identity & Provenance Controls
- **Repository & Revision Set:** `<repo>`, exact `(fix_id, base_sha, head_sha)` table (`fix_shas.csv` SHA-256).
- **Canonical Environment:** Docker image tag, exact `IMAGE_DIGEST`, layer fingerprint, OS, Python version, pytest version, worker count (`1` serial), execution mode (`restricted`).
- **Source Branch SHAs:** M2 `<sha>`, M3 `<sha>`, M4 `<sha>`, M5 `<sha>`, `stie_metrics.py` version, `eval_input.json` SHA-256.
- **Ground-Truth Oracle:** Oracle method, repeats per tree (`>= 3`), confirmed vs. excluded pairs (`fault_labels.json` SHA-256), explicit statement of oracle limitations.
- **Preregistered Thresholds:** Link to approved threshold record (`L-10`) or explicit statement `NOT PREREGISTERED — descriptive only`.

### 2. Per-Arm Summary Table (Arms A–D & M4 Benchmarks)
Columns (from `arm_summary.csv` — **never replace `N/A` with `0%` or `100%`**):
`| Arm / Benchmark | Mode | Computed / Total | Test Reduction (med, IQR) | Duration-Weighted Reduction (med) | Test Recall Micro (hits/total) | Change Recall (Wilson 95%) | Selected-Run Speedup & Rel. Time Saved | End-to-End Speedup & Rel. Time Saved (amort=k) | Fallback Rate & Tiers | Misses | Notes / Quarantine |`

### 3. Paired Comparisons (Same Revisions Only)
Columns (from `paired_comparisons.csv`):
- `C vs A` (static effect without fallback), `D vs B` (static effect with fallback), `B vs A` (fallback effect on coverage), `D vs C` (fallback effect on hybrid).
- Report median difference, `n`, bootstrap 95% CI only when `n >= 5` (else `n < 5: no confidence interval`), changes detected by only one arm, and paired selected-run & end-to-end speedup ratios.

### 4. Miss Register & Joint M3/M5 Classification
- One row per missed `(revision_id, arm, test_id)` pair (never aggregate percentages only).
- Fields: `revision_id`, `arm`, `test_id`, `fallback_status`, `cause_category` (from `miss_taxonomy.md`), `supporting_evidence`, `reviewer_m5`, `reviewer_m3`, `review_date`.
- Unknown causes remain explicitly labeled `other_or_unknown` (never guessed).

### 5. Overhead, Storage & Timing Breakdown
Separate tables — **never merge**:
1. **Per-fix single-run Docker costs:** coverage collection (`s`), export (`s`), snapshot DB size (`bytes`), total storage (`bytes`), selector analysis (`s`).
2. **Repeated canonical-host timing experiment (`>= 3` repeats):** plain serial vs. coverage overhead ratio, warm vs. cold end-to-end time, spread (`min`, `median`, `max`).
3. **Rerun cost & worker-seconds:** report measured values or `N/A` with explicit reason.

### 6. Controls, Exclusions & Instability
- Canonical unstable-test count and repeat-count limitation (`9` runs ≠ proof of zero rare flakiness).
- Excluded tests (`skipped`, `pre_existing_failure`, `setup_or_collection_error`, `flaky_or_inconsistent`, `infrastructure_error`), duplicate-ID counts, out-of-inventory ID counts, and any quarantined arms (e.g., partial Arm C).

### 7. Limitations & Claim-to-Evidence Traceability Table
`| Claim ID | Exact Claim Made in Report | Evidence File & Commit SHA | Limitation / Qualification |`

---

## PART B — POPULATED EXAMPLE SECTION (Real Verified Evidence, 2026-12-24)

> **Scope Warning:** This populated example uses **verified pre-oracle evidence** on branch `m5-evidence`: (i) M2's 9 canonical Docker runs, (ii) M4's frozen 5-fix parent snapshots (`1bbf2cc`), and (iii) M5's quarantined legacy 8-case Windows Stage D pilot (`stie_metrics.py v1.1.0`). It is **NOT** the final five-revision integrated A–D result (which awaits Hassan's L-8 approval and M2's 30 canonical oracle runs).

### Example §2 — Legacy Stage D Pilot Summary (`stie_metrics.py v1.1.0`, Windows / Python 3.15.2, Quarantined Pilot)
Source: `m5_next/evidence_v2/stage_d_pilot_v11/arm_summary.csv` (`--strict-duplicates`, 0 duplicate IDs detected).

| Pilot Selector (Shadow Only) | Computed | Test Reduction (Median) | Duration-Weighted Reduction (Median) | Test Recall Micro (1-Replay Pilot) | Selected-Run Speedup (Est.) | Selected-Run Rel. Time Saved (Est.) | End-to-End Speedup | Misses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `coverage` (pinned-commit file-level) | 8/8 | `0.3955` (39.6%) | `0.1718` (17.2%) | `1.0` (`11/11`) | `1.2082×` | `0.1723` (17.2%) | `N/A` (missing analysis/setup/cov) | `0` |
| `path` (`test_<stem>.py`) | 8/8 | `0.9973` (99.7%) | `1.0000` (100.0%) | `0.0` (`0/11`) | `9622.9×` (`n=6`, 2 empty) | `0.9997` (100.0%) | `N/A` | `11` (`unreviewed:11`) |
| `static` (naive import closure) | 8/8 | `0.0315` (3.2%) | `0.0022` (0.2%) | `1.0` (`11/11`) | `1.0022×` | `0.0022` (0.2%) | `N/A` | `0` |

*Key methodological insight demonstrated by `v1.1.0`:* On the legacy pilot, file-level coverage reduced test *count* by `39.6%` median, yet reduced estimated *runtime* (`duration_weighted_reduction`) by only **`17.2%`** (`1.21×` speedup) because Black's slow formatting fixture tests remained selected.

### Example §5 — M4 Per-Fix Single-Run Docker Overhead (`1bbf2cc`, Separate From 3-Repeat Experiment)
Source: `m5_next/evidence_v2/stage_d_5rev/five_revision_reconciliation.csv` (single run per revision; `worker_seconds = N/A`, `rerun_cost_s = N/A`).

| Fix | Head Suite Outcomes (Docker) | Head Wall (s, 1 run) | Parent Cov Collection (s, 1 run) | Parent Export (s, 1 run) | Parent SQLite DB Size (MiB) | Parent Total Snapshot Storage (MiB) |
|---|---|---:|---:|---:|---:|---:|
| `fix-5687` | `793` pass / `3` skip / `0` fail | `66.569` | `288.015` | `8.174` | `40.09` | `116.61` |
| `fix-5619` | `783` pass / `3` skip / `0` fail | `65.963` | `290.708` | `8.207` | `39.95` | `116.03` |
| `fix-5666` | `781` pass / `3` skip / `0` fail | `64.984` | `292.748` | `8.021` | `39.97` | `116.06` |
| `fix-5683` | `780` pass / `3` skip / `0` fail | `64.697` | `286.621` | `8.214` | `39.77` | `115.60` |
| `fix-5686` | `779` pass / `3` skip / `0` fail | `68.023` | `279.262` | `8.034` | `39.68` | `115.24` |

*(Separate 3-repeat canonical-host experiment at `0aa7ce69...`, `experiments/m4/overhead-evidence/paired-timings.csv`: plain serial `63.1 / 62.9 / 69.7 s` vs. with coverage `288.5 / 284.6 / 298.4 s`, export `30.6–32.7 s`.)*

### Example §7 — Claim-to-Evidence Traceability
| Claim ID | Claim | Exact Evidence Path | Qualification / Limit |
|---|---|---|---|
| `C-01` | M2's canonical image produces `793` passing, `3` skipped, `0` unstable across 9 runs | `m5_next/evidence_v2/stability/all9/repeat_summary.md` | 9-run sample does not prove zero rare flakiness |
| `C-02` | M5 independently verified M2's Docker archive (`black-ref-0aa7ce6.tar.gz`) | `m5_next/evidence_v2/m2_docker_image_verification.md` | Verified Image ID, Layer Fingerprint, Python 3.12.16, pytest 9.2.0 |
| `C-03` | BugsInPy pilot reproduced 10/10 Black bugs (10/11 triggers valid; Bug 6 trigger 1 = `fixture_error`) | `m5_next/evidence_v2/bugsinpy/bugsinpy_pilot_corrected.md` | Supplementary benchmark (Python 3.8.3); `_black_version.py` workaround required |
| `C-04` | Legacy `d_42047e10` `292` vs `354` gap is function-only (`292`) vs exact including class-based (`+62 = 354`) | `m5_next/evidence_v2/stage_d_pilot_v11/diag_42047e10_cov` | Legacy pilot quarantined; awaiting L-5 rule confirmation |
