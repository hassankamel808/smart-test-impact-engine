"""Mock engine: returns predefined results. It does NOT analyse anything."""
import json
from pathlib import Path
from typing import Any, Dict, List, Union

from .interface import EngineError, validate_result


class MockSelectionEngine:
    def __init__(self, fixture_path: Union[str, Path]):
        self.fixture_path = Path(fixture_path)

    def select(
        self,
        repo: str,
        base: str,
        head: str,
        changed_files: List[str],
        mode: str,
    ) -> Dict[str, Any]:
        # Inputs are accepted (same signature as the real engine) but ignored.
        try:
            with self.fixture_path.open(encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            raise EngineError(f"Mock fixture not found: {self.fixture_path}")
        except json.JSONDecodeError as exc:
            raise EngineError(
                f"Mock fixture is not valid JSON ({self.fixture_path}): {exc}"
            )
        return validate_result(data)
