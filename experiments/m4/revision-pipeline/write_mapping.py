"""Write mapping-status.csv for a revision snapshot using the shared rules in mapping.py.

Usage: python write_mapping.py SNAPSHOT_DIRECTORY
"""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mapping import fallback_set, mapping_rows, write_mapping  # noqa: E402
from validate_snapshot import snapshot_id, validate_snapshot  # noqa: E402

snapshot = Path(sys.argv[1])
manifest = validate_snapshot(snapshot)
rows = mapping_rows(snapshot, manifest)
write_mapping(rows, snapshot_id(manifest), snapshot / "mapping-status.csv")
print(json.dumps({
    "snapshot_id": snapshot_id(manifest),
    "commit": manifest["commit_sha"],
    "tests": len(rows),
    "outcomes": dict(Counter(row["outcome"] for row in rows)),
    "mapped": sum(row["mapping_status"] == "mapped" for row in rows),
    "mandatory_fallback": len(fallback_set(rows)),
}))
