"""Human-readable display of selection decisions."""
from typing import Any, Dict, List

from .engines.interface import KNOWN_REASONS, SELECTED_DECISIONS, SKIPPED_DECISIONS


def split_decisions(result: Dict[str, Any]):
    decisions = result["decisions"]
    selected = [d for d in decisions if d["decision"] in SELECTED_DECISIONS]
    skipped = [d for d in decisions if d["decision"] in SKIPPED_DECISIONS]
    return selected, skipped


def _reason(item: Dict[str, str]) -> str:
    reason = item["reason"]
    if reason not in KNOWN_REASONS:
        return f"{reason} (unrecognized reason code)"
    return reason


def _section(title: str, items: List[Dict[str, str]], marker: str) -> List[str]:
    lines = ["", f"{title} ({len(items)})", "-" * 40]
    if not items:
        lines.append("  (none)")
    for item in items:
        lines.append(f"{marker} {item['test_id']}")
        lines.append(f"    Reason: {_reason(item)}")
    return lines


def render_decisions(result: Dict[str, Any], source: str) -> str:
    selected, skipped = split_decisions(result)
    lines = [
        "Smart Test Impact Engine",
        f"Result source: {source.upper()}",
    ]
    if source == "mock":
        lines.append("WARNING: Results are simulated.")
    lines += ["", "TEST SELECTION RESULTS", "=" * 50]
    lines += _section("Selected tests", selected, "+")
    lines += _section("Skipped tests", skipped, "-")
    return "\n".join(lines)
