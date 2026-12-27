# M3 (`38ae5d6`) vs M4 (`1bbf2cc`) Cross-Interface Reason-Code & Symbol Audit (Finding H1)

- Generated: `2026-12-27T14:20:39+00:00` by `audit_m3_m4_crosswalk.py 1.0.0`
- M4 ref: `origin/m4-review-response` @ `1bbf2cca4c0b793337ba4d8cbffad92c1fc98138`
- M3 ref: `origin/m3_update` @ `38ae5d69ff0cef3d8d2e9b345df0d19d63884d65` (run `20261224-185541`)

## 1. M4 Four New Reason Values Crosswalk

| Reason Value | Occurrences in M4 (`dynamic-selection/`) | Preserved in M3 Arm B | Referenced in `src/hybrid_selector.py` | Status |
|---|---:|---:|---:|---|
| `CHANGED_TEST_FILE` | 241 | 241 | 0 | MATCH |
| `CHANGED_TEST_DATA` | 7 | 7 | 0 | MATCH |
| `NEW_TEST_AT_HEAD` | 0 | 13 | 2 | DIFF (M4=0, M3_B=13) |
| `FULL_SUITE_FALLBACK` | 0 | 0 | 5 | MATCH |

### All Reason Codes Dropped Between M4 `dynamic-selection/` and M3 Arm B
- **None (0 M4 reason codes dropped across all 5 fixes in M3 Arm B).**

## 2. M3 `changed_symbols.json` vs M4 Interim `changed_functions` Across All 5 Fixes

| Fix | M3 Symbols | M4 Functions | M4 File-Level Fallback | Exact Overlap | Only in M3 | Only in M4 |
|---|---:|---:|---|---:|---|---|
| `fix-5687` | 1 | 1 | none | 1 | none | none |
| `fix-5619` | 3 | 3 | src/black/mode.py | 3 | none | none |
| `fix-5666` | 1 | 1 | none | 1 | none | none |
| `fix-5683` | 1 | 1 | none | 1 | none | none |
| `fix-5686` | 1 | 1 | none | 1 | none | none |

## 3. Known Limitations & Remaining Contract Items
- M4's selector (`1bbf2cc`) still performs its own interim AST function extraction rather than directly consuming M3's `changed_symbols.json`; differences above document the exact gap until M4 consumes M3's authoritative file or both teams formally ratify the interim mapping.
- M4's cached-function helper rule (`1bbf2cc`) follows calls by name across modules but does **not** follow import aliases, callbacks, or dynamic dispatch (Finding H2 — documented limitation).
- Formal M3/M4 sign-off on `contracts/m3-m4-hybrid-contract.md` remains open.
