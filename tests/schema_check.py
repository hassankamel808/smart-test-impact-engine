"""Small checker for the JSON Schema keywords used in contracts/ (no extras)."""
import re

TYPES = {
    "object": dict, "array": list, "string": str, "integer": int,
    "boolean": bool, "null": type(None),
}


def check(value, schema, where="$"):
    kinds = schema.get("type")

    if kinds:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        assert any(isinstance(value, TYPES[k]) for k in kinds), (where, kinds)

    if "enum" in schema:
        assert value in schema["enum"], (where, value)

    if "pattern" in schema and isinstance(value, str):
        assert re.search(schema["pattern"], value), (where, value)

    if isinstance(value, dict):
        for key in schema.get("required", []):
            assert key in value, (where, "missing", key)

        for key, child in schema.get("properties", {}).items():
            if key in value:
                check(value[key], child, f"{where}.{key}")

    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            check(item, schema["items"], f"{where}[{index}]")
