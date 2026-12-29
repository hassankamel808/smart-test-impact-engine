# M3/M4 Hybrid integration demonstration

This answers leader review 2, point 8. It runs M3's **unmodified** `src/hybrid_selector.py` on M4's agreed JSON and on M3's own static output, both for the **same** base and head SHAs. It runs inside the pinned revision image for the head. Then it checks the results and executes the final selection with pytest.

```bash
bash experiments/m4/integration-demo/run_demo.sh fix-5666 origin/member_3
```

| Input | Value |
| --- | --- |
| Pair | fix-5666: base `a2673740565ec4c29a265c74ea93a2e6da2db79b`, head `4799e3405c070545855722647cbc965eb527b41e` |
| M3 code | `origin/member_3` at `129012a`. `hybrid_selector.py` SHA-256 `22492cb9…2173`, checked equal to the committed file |
| M4 input | `dynamic-selection/fix-5666.json`, written by `export_for_hybrid.py` to M3's expected path `src/output/m4_results.json`. It has 38 tests, `selection_status: complete`, and parent snapshot `41f2cda0…` |
| M3 static input | M3's own `experiments/m3/evaluation/fix-5666/selected_tests.json` (48 tests), same SHAs |
| Image | `black-rev:4799e3405c07`, network off, read-only, M3's checkout mounted read-only |

M4 changed nothing in M3's code or input paths. The adapter only copies files into M3's expected location.

## Results ([verification.json](results/fix-5666/verification.json))

**13 PASS, 1 FAIL, 5 FINDING.** The demo exits 1 because of the one FAIL. Its cause is in M3's static input, explained below.

| Requirement from review 2 | Result | Evidence |
| --- | --- | --- |
| M3 input is accepted | PASS | `Static Analysis: loaded successfully.` |
| M4 input is accepted | PASS | `M4: loaded successfully.` |
| Commit compatibility passes | PASS | identical full SHAs in both inputs and in the output |
| IDs are normalised and deduplicated | PASS | 38 + 48 raw → 38 + 48 normalised, 86 unique |
| Hybrid = union of M3 and M4 | PASS | 38 + 48 − 0 overlap = 86 (Arm C) |
| Source of each test is visible | PASS | M4 reason codes and `STATIC_DEPENDENCY` kept per test |
| M4 status is preserved | PASS | `complete` → `analysis_completeness: complete`. A `partial` M4 input is reported as "M4 selection status is 'partial'" |
| M4 fallback, fallback_reason and snapshot identity are preserved | **FINDING (M3)** | `hybrid_results.json` has no field for them. They stay only in `m4_results.json` and `m4_provenance.json` next to it |
| Final IDs can be consumed by the execution layer | **FAIL (M3 input)**; M4 part PASS | see below |
| M4 partial and M3 unavailable: no silent dynamic-only selection | Arm D **PASS**; Arm C **FINDING (M3)** | see below |
| Different pair: results are never combined | PASS | Arm C selects 0; Arm D falls back (path-based, 560 tests) |

### Execution layer

- **M3's final `test_id` isn't a pytest node ID.** `tests.test_format::x` makes `pytest --collect-only` exit 4.
- **`test_file` mixes two forms.** It is repository-relative for M4's tests (38) and an absolute Windows path for M3's static tests (48, `D:\GP\…`).
- [hybrid_to_pytest_ids.py](hybrid_to_pytest_ids.py) maps each Hybrid ID back to node IDs from the head inventory, using M3's own normalisation rule. Of the 86 IDs, 68 match exactly, 12 are function-level IDs that expand to their parametrisations, and **6 don't resolve**. That gives 435 node IDs, which ran in the pinned head image: **432 passed, 3 skipped, exit 0**.
- **Every M4 ID resolves** (`execution-m4`: PASS).
- **The 6 unresolved IDs all come from M3's static input:**
  - 2 write a class method as `BlackTestCase.test_one_empty_line`, where pytest uses `BlackTestCase::test_one_empty_line`.
  - 4 name tests that **don't exist at this head**: `test_bare_question_mark_usage_noop`, `test_non_magic_get_ipython_calls`, `test_non_python_notebook_from_kernelspec` and `test_python_notebook_from_kernelspec`. They were added upstream by Black PR #5749 (2026-12-02) and PR #5832 (2026-12-09). The head `4799e340` is dated 2026-11-14.

  **So M3's static analysis for this historical pair was run on a later Black checkout than the SHAs it reports.** That is the same "later-revision data" issue review 1 raised for M4. It's M3's to fix: analyse the checked-out base and head, and collect tests at the head.

### M4 partial and M3 unavailable

Run with the same pair's earlier pilot output, which is `partial` (from `3aeed22`), and no static file:

| Arm | Selected | Fallback | Completeness |
| --- | --- | --- | --- |
| C (fallback off) | 39, **exactly the partial M4 set** | no | `partial`: "Static input is unavailable…; M4 selection status is 'partial'" |
| D (fallback on) | 565 (path-based tier, includes all 39) | yes | `partial` |

M3's current code (`129012a`) no longer has the `DYNAMIC_ONLY` strategy the review mentions. It was replaced by Arms C and D.

- **Arm D does not run an incomplete dynamic-only selection.**
- **Arm C does.** It is labelled `partial`, not hidden, but Arm C applies no widening.

Whether Arm C may be executed in that case is M3's and the leader's decision. M4's proposal: when the static input is unavailable and M4 is `partial`, Arm C should refuse to produce an executable selection, or should select the full suite.

### Also noted

- With a commit mismatch, **Arm C returns 0 tests** and Arm D returns the path-based tier (560), not the full suite. M4's outputs are unaffected.
- M3's static selection is function-granular. Its 12 parametrised-function IDs expand to hundreds of node IDs, and that, not M4, drives the 435-test execution.

## Proposed for M3 (not changed by M4)

1. Emit real pytest node IDs (`tests/test_x.py::Class::method[param]`) and repository-relative `test_file` in `hybrid_results.json`. Normalise only for comparison.
2. Run static analysis and test collection on the exact base and head checkouts.
3. Copy `m4.fallback`, `m4.fallback_reason`, `m4.selection_status` and a reference to `m4_provenance.json` (snapshot ID) into `hybrid_results.json`.
4. Decide the Arm C rule for a partial M4 input when static is unavailable.
5. Confirm the new M4 `reason` values listed in [the contract](../../../contracts/m3-m4-hybrid-contract.md).
6. Decide what Arm C does on a commit mismatch. It currently returns an empty selection (0 tests) and exits 0.
