
"""Compare Base and Head symbol maps."""


def compare_symbols(base_symbols, head_symbols):
    base_names = set(base_symbols)
    head_names = set(head_symbols)

    added = [
        {
            **head_symbols[name],
            "base_qualified_name": None,
            "head_qualified_name": name,
            "change_type": "added",
        }
        for name in sorted(head_names - base_names)
    ]
    deleted = [
        {
            **base_symbols[name],
            "base_qualified_name": name,
            "head_qualified_name": None,
            "change_type": "deleted",
        }
        for name in sorted(base_names - head_names)
    ]
    modified = []
    unchanged = []

    for name in sorted(base_names & head_names):
        base_symbol = base_symbols[name]
        head_symbol = head_symbols[name]

        if base_symbol["fingerprint"] != head_symbol["fingerprint"]:
            modified.append({
                "name": name,

                # Preserve symbol identity in both revisions
                "base_qualified_name": base_symbol.get("qualified_name"),
                "head_qualified_name": head_symbol.get("qualified_name"),

                # Preserve symbol type
                "base_type": base_symbol["type"],
                "head_type": head_symbol["type"],

                # Preserve line ranges in both revisions
                "base_line_start": base_symbol["line_start"],
                "base_line_end": base_symbol["line_end"],
                "head_line_start": head_symbol["line_start"],
                "head_line_end": head_symbol["line_end"],

                # Explicit change classification
                "change_type": "modified",
            })

        else:
            unchanged.append(head_symbol)

    return {
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "unchanged": unchanged,
    }
