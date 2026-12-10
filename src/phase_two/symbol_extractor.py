"""Extract functions, classes, methods, and nested functions using Python AST."""
import ast


class SymbolExtractor(ast.NodeVisitor):
    def __init__(self):
        self.symbols = {}
        self.scope_names = []
        self.scope_kinds = []

    def _record(self, node, kind):
        qualified_name = ".".join(self.scope_names + [node.name])
        self.symbols[qualified_name] = {
            "name": node.name,
            "qualified_name": qualified_name,
            "type": kind,
            "line_start": getattr(node, "lineno", None),
            "line_end": getattr(node, "end_lineno", None),
            # AST fingerprint ignores whitespace and line-number changes.
            "fingerprint": ast.dump(node, include_attributes=False),
        }

    def visit_ClassDef(self, node):
        self._record(node, "class" if not self.scope_kinds else "nested_class")
        self.scope_names.append(node.name)
        self.scope_kinds.append("class")
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope_names.pop()

    def visit_FunctionDef(self, node):
        if self.scope_kinds and self.scope_kinds[-1] == "class":
            kind = "method"
        elif self.scope_kinds:
            kind = "nested_function"
        else:
            kind = "function"
        self._record(node, kind)
        self.scope_names.append(node.name)
        self.scope_kinds.append("function")
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope_names.pop()

    def visit_AsyncFunctionDef(self, node):
        if self.scope_kinds and self.scope_kinds[-1] == "class":
            kind = "async_method"
        elif self.scope_kinds:
            kind = "nested_async_function"
        else:
            kind = "async_function"
        self._record(node, kind)
        self.scope_names.append(node.name)
        self.scope_kinds.append("function")
        self.generic_visit(node)
        self.scope_kinds.pop()
        self.scope_names.pop()


def extract_symbols(source):
    """Return (symbol_map, error). symbol_map keys are qualified names."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {}, f"SyntaxError: {exc.msg} (line {exc.lineno})"
    extractor = SymbolExtractor()
    extractor.visit(tree)
    return extractor.symbols, None
