"""Engine interface: the contract between the CLI and any selection engine.

PROPOSAL - the exact signature and fields must be agreed with M3.
"""
from typing import Any, Dict, List, Protocol

SELECTED_DECISIONS = ("RUN", "RUN_FALLBACK")
SKIPPED_DECISIONS = ("SKIP",)
VALID_DECISIONS = SELECTED_DECISIONS + SKIPPED_DECISIONS

# Proposed reason codes (NOT confirmed with M3). Unknown reasons are still
# displayed, but flagged.
KNOWN_REASONS = (
    "COVERAGE_MATCH",
    "DEPENDENCY_MATCH",
    "FALLBACK",
    "NO_RELEVANT_EVIDENCE",
)


class EngineError(Exception):
    """Engine could not produce a result (missing fixture, bad JSON, ...)."""


class ResultFormatError(EngineError):
    """The engine returned a result that does not match the agreed structure."""


class SelectionEngine(Protocol):
    def select(
        self,
        repo: str,
        base: str,
        head: str,
        changed_files: List[str],
        mode: str,
    ) -> Dict[str, Any]:
        ...


def validate_result(result: Any) -> Dict[str, Any]:
    """Check the structural minimum the CLI needs. Returns the result."""
    if not isinstance(result, dict):
        raise ResultFormatError("Engine result must be a JSON object")
    decisions = result.get("decisions")
    if not isinstance(decisions, list):
        raise ResultFormatError("Engine result is missing a 'decisions' list")
    for i, item in enumerate(decisions):
        if not isinstance(item, dict):
            raise ResultFormatError(f"Decision #{i} is not an object")
        for key in ("test_id", "decision", "reason"):
            if not isinstance(item.get(key), str) or not item[key]:
                raise ResultFormatError(
                    f"Decision #{i} is missing a valid '{key}' field"
                )
        if item["decision"] not in VALID_DECISIONS:
            raise ResultFormatError(
                f"Decision #{i} has unknown decision '{item['decision']}' "
                f"(expected one of {', '.join(VALID_DECISIONS)})"
            )
    return result
