"""
Export the changed symbols shared between M3 and M4 (changed_symbols.json).

The format is an M3 PROPOSAL: M4, M5 and M1 have not approved it yet.

    python -m src.changed_symbols symbol_analysis.json changed_symbols.json
"""
import argparse
import json
from pathlib import Path


SCHEMA_VERSION = "changed-symbols/1-draft"


def _lines(symbol, side):
    start = symbol.get(f"{side}_line_start")
    end = symbol.get(f"{side}_line_end")

    # Added and deleted symbols carry one unprefixed range.
    present = symbol.get("change_type") == (
        "added" if side == "head" else "deleted"
    )

    if start is None and present:
        start, end = symbol.get("line_start"), symbol.get("line_end")

    return None if start is None else [start, end]


def build_changed_symbols(symbol_report):

    files = []

    for result in symbol_report["results"]:

        symbols = []

        for change in ("added", "modified", "deleted"):
            for symbol in result.get("symbols", {}).get(change, []):
                symbols.append({
                    "qualified_name": (
                        symbol.get("head_qualified_name")
                        or symbol.get("base_qualified_name")
                        or symbol.get("qualified_name")
                        or symbol.get("name")
                    ),
                    "kind": (
                        symbol.get("head_type")
                        or symbol.get("type")
                        or symbol.get("base_type")
                    ),
                    "change_type": change,
                    "base_lines": _lines(symbol, "base"),
                    "head_lines": _lines(symbol, "head"),
                })

        files.append({
            "path": result["file"],
            "old_path": result.get("old_path"),
            "status": result["status"],
            "python": not result.get("skipped", False),
            "module_level_changed": bool(result.get("module_level_changed")),
            "errors": result.get("errors", []),
            "symbols": symbols,
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "base_commit": symbol_report["base_commit"],
        "head_commit": symbol_report["head_commit"],
        "files": files,
    }


def export_changed_symbols(symbol_report_path, output_path):

    report = json.loads(
        Path(symbol_report_path).read_text(encoding="utf-8-sig")
    )
    output = build_changed_symbols(report)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(
        json.dumps(output, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("symbol_report")
    parser.add_argument("output")
    arguments = parser.parse_args()
    export_changed_symbols(arguments.symbol_report, arguments.output)
