"""Compare Base and Head symbol maps."""


def compare_symbols(base_symbols, head_symbols):
    base_names = set(base_symbols)
    head_names = set(head_symbols)

    added = [head_symbols[name] for name in sorted(head_names - base_names)]
    deleted = [base_symbols[name] for name in sorted(base_names - head_names)]
    modified = []
    unchanged = []

    for name in sorted(base_names & head_names):
        base_symbol = base_symbols[name]
        head_symbol = head_symbols[name]
        if base_symbol["fingerprint"] != head_symbol["fingerprint"]:
            modified.append({
                "name": name,
                "type": head_symbol["type"],
                "base_line_start": base_symbol["line_start"],
                "base_line_end": base_symbol["line_end"],
                "head_line_start": head_symbol["line_start"],
                "head_line_end": head_symbol["line_end"],
        })
        else:
            unchanged.append(head_symbol)

    return {
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "unchanged": unchanged,
    }
