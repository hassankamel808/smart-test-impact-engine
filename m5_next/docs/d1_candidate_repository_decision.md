# D1 — Candidate Repository Decision Record (`psf/black`)

- **Owner:** M5 (Omar Mohey) with M4 (Aly Tamer)
- **Status:** **PROPOSED / AWAITING FORMAL LEADER APPROVAL** (working primary repository for First-Semester Prototype; pending formal entry in `decisions/technology-log.md`)
- **Date:** `2026-12-24`
- **Primary repository:** `psf/black` (`https://github.com/psf/black`)
- **Pinned baseline commit:** `0aa7ce6926f097d06e348edf89937d3f770b37f1`
- **Supplementary / backup benchmark:** BugsInPy historical Black subset (10 reproduced bugs under Python 3.8.3 with disclosed `_black_version.py` workaround; separate benchmark, never pooled with modern five-revision labels). A second modern Python pytest repository remains the recommended second-semester backup to address Black's single-module fixture concentration threat.

## 1. Selection Criteria & Verified Measurements

| Criterion | Verified Evidence (`psf/black` @ `0aa7ce69...`) | Source Artifact | Status |
|---|---|---|---|
| **Open license** | **The MIT License (MIT)**, Copyright (c) 2018 Łukasz Langa — verified directly from `git show 0aa7ce69...:LICENSE` | `psf/black:LICENSE` | **Verified** |
| **Pytest suite & stable node IDs** | `796` collected node IDs, `0` collection errors; 100% identical across M2 Docker, M4 canonical snapshot, and M5 Windows (`0` diffs) | `m5_submission_v1/B_canonical_stability/` | **Verified** |
| **Pinned container, no external services** | M2 Docker image `black-ref:0aa7ce6` (`sha256:97ad1d4c...`, Python `3.12.16`, pytest `9.2.0`, `--network none`, restricted runner); independently load-verified by M5 (`5a6f9e3a...`) | `m5_next/evidence_v2/m2_docker_image_verification.md` | **Verified** |
| **Measured suite size & duration** | Canonical Docker: `793` passed, `3` skipped, `0` failed, `0` unstable in 9 runs; ~`63–70 s` plain serial (M4 canonical host), ~`285–298 s` with `COVERAGE_CORE=ctrace` (~`4.4×`). Local Windows supplementary: `780` passed, `16` skipped, `156.2 s` plain vs `494.5 s` cov (`3.17×`). | `m5_next/evidence_v2/stability/`, `experiments/m4/overhead-evidence/paired-timings.csv` | **Verified** |
| **Consecutive commits with meaningful source changes** | M4 froze 5 single-parent upstream fix commits (`fix-5687`, `fix-5619`, `fix-5666`, `fix-5683`, `fix-5686`) with verified parent snapshots & per-revision inventories (`781–796` tests) | `m5_next/evidence_v2/stage_d_5rev/five_revision_reconciliation.csv` | **Verified (PR pending Hassan sign-off)** |
| **Non-trivial test impact discrimination** | Confirmed across modules: focused changes select `4.8%–14.0%` (M4 dynamic `38/784` on `fix-5666`, `110/783` on `fix-5683`; M5 pilot `91/796` on `ranges.py`) while central modules select `36%–69%` (`fix-5686`, `fix-5619`) | `five_revision_reconciliation.csv`, `M5_Followup_Report.pdf` | **Verified** |
| **Supervisor / Leader approval** | Used throughout first-semester plan (`Team BA011`, p. 2: *"psf/black as the primary candidate repository"*); formal sign-off in `decisions/technology-log.md` pending | `decisions/technology-log.md` | **Pending Hassan** |

## 2. Recorded Traits That Hurt Selection (Disclosed)
1. **High fixture-module concentration:** Black relies heavily on parameterized formatting tests (`tests/test_format.py::test_simple_format[...]`). Naive filename path rules (`test_<module>.py`) miss almost all faults (`0/11` in M5's Windows pilot).
2. **Central `src/black/__init__.py` re-exports:** Naive module-level import closure selects `91%–97%` of the suite; finer AST/symbol analysis (M3) and function-level coverage (M4) are required.
3. **`blackd` process pool (`ProcessPoolExecutor`):** `38/44` `blackd` tests map only to `src/blackd` and not `src/black`, creating a known coverage blind spot (`L-6`).
4. **Cross-platform skip drift:** Windows/Python 3.15 skips 16 tests vs. 3 on canonical Linux/Python 3.12.16. All official experiments must stay on the pinned Linux Docker image.

## 3. Recommendation & What Would Change It
- **Recommendation:** Formally approve **`psf/black` (`0aa7ce69...`)** as the **primary first-semester benchmark**, paired with the BugsInPy 10-bug set strictly as a **separate supplementary benchmark**.
- **Condition that would change the decision:** If M2's canonical 3+3 common-test oracle replay yields too few verified fault-revealing pairs (e.g., `< 3` fixes with confirmed labels) or if a second-semester generalization study is required, add a second modern Python pytest repository with non-fixture unit tests as the backup/secondary benchmark.

Approved by (Team Leader): ____  Date: ____
