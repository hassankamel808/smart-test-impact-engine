"""
Re-run ONLY the hybrid stage on saved static outputs (no Black clone needed).

The static evidence is whatever the saved run produced; phases 1-4 are not
re-run, so this does not show the effect of the current graph changes.

    python scripts/replay_hybrid.py SAVED_RUN_DIR OUT_DIR
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from run_all_experiments import ARMS, FIXES  # noqa: E402
from src import hybrid_selector as hybrid  # noqa: E402
from src.changed_symbols import export_changed_symbols  # noqa: E402


def main(saved, out):
    saved, out = Path(saved), Path(out)
    m4 = ROOT / "experiments" / "m4"
    rows = []

    for fix, revisions in FIXES.items():
        export_changed_symbols(
            saved / fix / "symbol_analysis.json",
            out / fix / "changed_symbols.json",
        )

        for arm in ARMS:
            with tempfile.TemporaryDirectory() as scratch:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = hybrid.run_hybrid(
                        arm, m4 / "dynamic-selection" / f"{fix}.json",
                        saved / fix / "selected_tests.json", scratch,
                        m4 / "path_test_map.json",
                        head_commit=revisions["head"],
                        base_commit=revisions["base"],
                    )

                target = out / fix / f"arm_{arm}"
                target.mkdir(parents=True, exist_ok=True)

                for name in ("candidate_ids.txt", "selected_ids.txt",
                             "id_reconciliation.json"):
                    if (Path(scratch) / name).is_file():
                        shutil.copy(Path(scratch) / name, target / name)

            ids = json.loads(
                (target / "id_reconciliation.json").read_text("utf-8"))
            rows.append({
                "fix": fix, "arm": arm,
                "base_commit": revisions["base"],
                "head_commit": revisions["head"],
                "inventory_count": ids["head_inventory_count"],
                "inventory_sha256": ids["head_inventory_sha256"],
                "candidate": ids["candidate"]["total"],
                "action": result["execution"]["action"],
                "dispatched": ids["execution"]["total"],
                "duplicates": sum(len(ids[k]["duplicates"])
                                  for k in ("candidate", "execution")),
                "unresolved": sum(len(ids[k]["unresolved"])
                                  for k in ("candidate", "execution")),
                "execution_safe": result["execution_safe"],
            })

    (out / "summary.json").write_text(json.dumps(rows, indent=2), "utf-8")

    for row in rows:
        print(row["fix"], row["arm"], row["inventory_count"], row["candidate"],
              row["action"], row["dispatched"], row["duplicates"],
              row["unresolved"], row["execution_safe"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
