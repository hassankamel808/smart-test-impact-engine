# Engine Interface (PROPOSAL - to be agreed with M3)

The CLI talks to any selection engine through one method. It does not depend on
internal engine functions, so the mock engine can later be replaced by M3's real
engine without changing the CLI, display or summary code.

```python
class SelectionEngine(Protocol):
    def select(self, repo: str, base: str, head: str,
               changed_files: list[str], mode: str) -> dict: ...
```

## Input

| Field | Description |
|---|---|
| `repo` | Repository path |
| `base` | Base commit SHA |
| `head` | Head commit SHA |
| `changed_files` | List of changed file paths, relative to the repo, de-duplicated |
| `mode` | Selection strategy (placeholder; default value `"default"`) |

## Output

```json
{
  "analysis_complete": true,
  "summary": {"total_tests": 5, "selected_tests": 3, "skipped_tests": 2},
  "decisions": [
    {"test_id": "tests/test_payment.py::test_payment",
     "decision": "RUN", "reason": "COVERAGE_MATCH"}
  ]
}
```

| Field | Description |
|---|---|
| `decisions` | **Required.** One entry per test: `test_id`, `decision`, `reason` (all non-empty strings) |
| `decision` values | `RUN`, `RUN_FALLBACK` (both counted as selected), `SKIP` |
| `summary` | Optional cross-check. The CLI computes counts from `decisions`; a mismatch produces a warning |
| `analysis_complete` | Whether analysis completed (proposed; not yet used by the CLI) |

## `result_source`

The CLI assigns `result_source` (`mock` / `real`) and `is_simulated` itself. Any
`result_source` value inside an engine's output is ignored.

## Reason codes (proposed, NOT confirmed)

| Code | Meaning |
|---|---|
| `COVERAGE_MATCH` | Test previously executed code that was changed |
| `DEPENDENCY_MATCH` | Test is connected to changed code through dependencies |
| `FALLBACK` | Selected because normal evidence was insufficient |
| `NO_RELEVANT_EVIDENCE` | No relevant connection was found |

Unknown reason codes are displayed as-is and flagged "unrecognized".

## Errors

- Engines raise `EngineError` for expected failures (shown to the user as a clean message).
- `RealSelectionEngine` currently raises `NotImplementedError`; the CLI reports it clearly.
- `--source real` additionally validates that `--repo` is a Git repository and that
  `--base` / `--head` are valid commits. Mock mode does not.

## Open questions for M3

1. Exact method signature and module/entry point to import.
2. Final reason-code names.
3. Should `RUN_FALLBACK` exist, or is fallback only a reason on `RUN`?
4. Meaning/values of `mode`.
5. How are engine errors / `analysis_complete = false` reported?
