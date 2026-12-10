"""Placeholder for M3's real engine. Intentionally NOT functional yet."""
from typing import Any, Dict, List


class RealSelectionEngine:
    def select(
        self,
        repo: str,
        base: str,
        head: str,
        changed_files: List[str],
        mode: str,
    ) -> Dict[str, Any]:
        # TODO: connect to M3's actual engine API once agreed.
        raise NotImplementedError("Real engine integration is not implemented yet")
