
# import ast
# import json
# import argparse

# from pathlib import Path
# from collections import defaultdict, deque


# # =========================================================
# # 1. GENERAL HELPERS
# # =========================================================

# IGNORED_DIRS = {
#     ".git",
#     ".venv",
#     "venv",
#     "__pycache__",
#     "site-packages",
#     "node_modules",
#     ".tox",
#     "build",
#     "dist"
# }

# BUILTINS = set(dir(__builtins__))


# def get_module_name(file_path, project_root):

#     relative_path = file_path.relative_to(project_root)

#     module_path = relative_path.with_suffix("")

#     parts = list(module_path.parts)

#     if parts and parts[-1] == "__init__":
#         parts.pop()

#     return ".".join(parts)


# def get_python_files(project_root):

#     files = []

#     for path in project_root.rglob("*.py"):

#         if any(part in IGNORED_DIRS for part in path.parts):
#             continue

#         files.append(path)

#     return files


# # =========================================================
# # 2. FUNCTION DEFINITIONS EXTRACTION
# # =========================================================

# class CallCollector(ast.NodeVisitor):

#     def __init__(self):

#         self.calls = []

#     def visit_Call(self, node):

#         self.calls.append(node)

#         self.generic_visit(node)

#     # Do not attribute nested function calls to their parent.
#     def visit_FunctionDef(self, node):
#         return

#     def visit_AsyncFunctionDef(self, node):
#         return

#     def visit_ClassDef(self, node):
#         return


# class DefinitionIndexer(ast.NodeVisitor):

#     def __init__(self, module_name, file_path):

#         self.module_name = module_name
#         self.file_path = file_path

#         self.class_stack = []
#         self.function_stack = []

#         self.functions = {}

#     def visit_ClassDef(self, node):

#         self.class_stack.append(node.name)

#         for statement in node.body:
#             self.visit(statement)

#         self.class_stack.pop()

#     def _visit_function(self, node):

#         qualified_parts = (
#             self.class_stack
#             + self.function_stack
#             + [node.name]
#         )

#         qualified_name = ".".join(qualified_parts)

#         function_id = (
#             f"{self.module_name}::{qualified_name}"
#         )

#         collector = CallCollector()

#         for statement in node.body:
#             collector.visit(statement)

#         self.functions[function_id] = {
#             "function_id": function_id,
#             "name": node.name,
#             "qualified_name": qualified_name,
#             "module": self.module_name,
#             "file": str(self.file_path),
#             "line_start": node.lineno,
#             "line_end": getattr(node, "end_lineno", node.lineno),
#             "type": "function",
#             "class_name": (
#                 self.class_stack[-1]
#                 if self.class_stack
#                 else None
#             ),
#             "calls": collector.calls
#         }

#         # Discover nested functions separately.
#         self.function_stack.append(node.name)

#         for statement in node.body:
#             self.visit(statement)

#         self.function_stack.pop()

#     def visit_FunctionDef(self, node):

#         self._visit_function(node)

#     def visit_AsyncFunctionDef(self, node):

#         self._visit_function(node)


# # =========================================================
# # 3. IMPORT EXTRACTION AND RESOLUTION
# # =========================================================

# def resolve_import_module(
#     imported_module,
#     current_module,
#     level,
#     available_modules
# ):

#     # Relative imports
#     if level:

#         current_package = current_module.split(".")[:-1]

#         remove_count = level - 1

#         if remove_count:
#             current_package = current_package[:-remove_count]

#         parts = current_package

#         if imported_module:
#             parts += imported_module.split(".")

#         candidate = ".".join(parts)

#         if candidate in available_modules:
#             return candidate

#         return None

#     # Absolute imports
#     if imported_module in available_modules:
#         return imported_module

#     # Example:
#     # import calculator
#     # may refer to src.calculator

#     matches = [
#         module
#         for module in available_modules
#         if module.endswith("." + imported_module)
#         or module == imported_module
#     ]

#     if len(matches) == 1:
#         return matches[0]

#     return None


# def extract_imports(
#     tree,
#     current_module,
#     available_modules
# ):

#     imported_symbols = {}
#     module_aliases = {}

#     for node in ast.walk(tree):

#         if isinstance(node, ast.ImportFrom):

#             imported_module = resolve_import_module(
#                 node.module or "",
#                 current_module,
#                 node.level,
#                 available_modules
#             )

#             if imported_module is None:
#                 continue

#             for alias in node.names:

#                 local_name = alias.asname or alias.name

#                 possible_submodule = (
#                     f"{imported_module}.{alias.name}"
#                 )

#                 if possible_submodule in available_modules:

#                     module_aliases[local_name] = (
#                         possible_submodule
#                     )

#                 else:

#                     imported_symbols[local_name] = (
#                         imported_module,
#                         alias.name
#                     )

#         elif isinstance(node, ast.Import):

#             for alias in node.names:

#                 local_name = alias.asname or alias.name.split(".")[0]

#                 imported_module = resolve_import_module(
#                     alias.name,
#                     current_module,
#                     0,
#                     available_modules
#                 )

#                 if imported_module:

#                     module_aliases[local_name] = (
#                         imported_module
#                     )

#     return imported_symbols, module_aliases


# # =========================================================
# # 4. CALL RESOLUTION
# # =========================================================

# def get_attribute_parts(node):

#     if isinstance(node, ast.Name):
#         return [node.id]

#     if isinstance(node, ast.Attribute):

#         return (
#             get_attribute_parts(node.value)
#             + [node.attr]
#         )

#     return []


# def resolve_call(
#     call_node,
#     caller,
#     imported_symbols,
#     module_aliases,
#     function_index
# ):

#     function = call_node.func

#     module = caller["module"]
#     caller_name = caller["qualified_name"]

#     # ---------------------------------------
#     # Case 1: multiply()
#     # ---------------------------------------

#     if isinstance(function, ast.Name):

#         name = function.id

#         # Imported function
#         if name in imported_symbols:

#             target_module, target_name = (
#                 imported_symbols[name]
#             )

#             return f"{target_module}::{target_name}"

#         # Function in the same class
#         if caller["class_name"]:

#             class_target = (
#                 f"{module}::"
#                 f"{caller['class_name']}.{name}"
#             )

#             if class_target in function_index:
#                 return class_target

#         # Function in the same module
#         local_target = f"{module}::{name}"

#         if local_target in function_index:
#             return local_target

#         # Nested function in the same scope
#         if "." in caller_name:

#             parent_scope = caller_name.rsplit(".", 1)[0]

#             nested_target = (
#                 f"{module}::{parent_scope}.{name}"
#             )

#             if nested_target in function_index:
#                 return nested_target

#         return None

#     # ---------------------------------------
#     # Case 2: calculator.multiply()
#     # ---------------------------------------

#     if isinstance(function, ast.Attribute):

#         parts = get_attribute_parts(function)

#         if len(parts) < 2:
#             return None

#         root = parts[0]
#         remaining = parts[1:]

#         # Module alias
#         if root in module_aliases:

#             target_module = module_aliases[root]

#             target_name = ".".join(remaining)

#             return f"{target_module}::{target_name}"

#         # Imported class alias: C.method()
#         if root in imported_symbols:

#             target_module, target_name = (
#                 imported_symbols[root]
#             )

#             full_name = ".".join(
#                 [target_name] + remaining
#             )

#             return f"{target_module}::{full_name}"

#         # self.method() or cls.method()
#         if root in {"self", "cls"} and caller["class_name"]:

#             method_name = remaining[-1]

#             return (
#                 f"{module}::"
#                 f"{caller['class_name']}.{method_name}"
#             )

#         # ClassName.method()
#         class_target = (
#             f"{module}::{root}.{'.'.join(remaining)}"
#         )

#         if class_target in function_index:
#             return class_target

#     return None


# # =========================================================
# # 5. BUILD FUNCTION INDEX AND DEPENDENCY EDGES
# # =========================================================

# def analyze_repository(project_root):

#     python_files = get_python_files(project_root)

#     parsed_files = {}
#     available_modules = set()

#     # First pass: parse all files and discover modules.

#     for file_path in python_files:

#         try:

#             source = file_path.read_text(
#                 encoding="utf-8"
#             )

#             tree = ast.parse(
#                 source,
#                 filename=str(file_path)
#             )

#             module_name = get_module_name(
#                 file_path,
#                 project_root
#             )

#             parsed_files[file_path] = {
#                 "tree": tree,
#                 "module": module_name
#             }

#             available_modules.add(module_name)

#         except (SyntaxError, UnicodeDecodeError, OSError):
#             continue

#     # Second pass: extract all function definitions.

#     function_index = {}

#     for file_path, data in parsed_files.items():

#         indexer = DefinitionIndexer(
#             data["module"],
#             file_path
#         )

#         indexer.visit(data["tree"])

#         function_index.update(indexer.functions)

#     # Third pass: extract imports and resolve calls.

#     edges = set()
#     unresolved_calls = []

#     for file_path, data in parsed_files.items():

#         module_name = data["module"]
#         tree = data["tree"]

#         imported_symbols, module_aliases = extract_imports(
#             tree,
#             module_name,
#             available_modules
#         )

#         file_functions = [
#             function
#             for function in function_index.values()
#             if function["file"] == str(file_path)
#         ]

#         for caller in file_functions:

#             for call_node in caller["calls"]:

#                 target = resolve_call(
#                     call_node,
#                     caller,
#                     imported_symbols,
#                     module_aliases,
#                     function_index
#                 )

#                 if target:

#                     edges.add(
#                         (caller["function_id"], target)
#                     )

#                 else:

#                     expression = ast.unparse(
#                         call_node.func
#                     )

#                     if (
#                         isinstance(call_node.func, ast.Name)
#                         and expression in BUILTINS
#                     ):
#                         continue

#                     unresolved_calls.append({
#                         "caller": caller["function_id"],
#                         "file": caller["file"],
#                         "line": call_node.lineno,
#                         "call": expression
#                     })

#     return function_index, edges, unresolved_calls


# # =========================================================
# # 6. BUILD REVERSE DEPENDENCY GRAPH
# # =========================================================

# def build_reverse_graph(edges):

#     reverse_graph = defaultdict(set)

#     for caller, callee in edges:

#         reverse_graph[callee].add(caller)

#     return reverse_graph


# # =========================================================
# # 7. READ PHASE 2 CHANGED SYMBOLS
# # =========================================================

# def extract_changed_functions(report, project_root):

#     changed_functions = []

#     for result in report.get("results", []):

#         file_path = Path(result["file"])

#         if not file_path.is_absolute():
#             file_path = project_root / file_path

#         file_path = file_path.resolve()

#         try:

#             module_name = get_module_name(
#                 file_path,
#                 project_root
#             )

#         except ValueError:
#             continue

#         symbols = result.get("symbols", {})

#         for category in ["added", "modified", "deleted"]:

#             for symbol in symbols.get(category, []):

#                 qualified_name = symbol.get(
#                     "qualified_name",
#                     symbol["name"]
#                 )

#                 function_id = (
#                     f"{module_name}::{qualified_name}"
#                 )

#                 changed_functions.append({
#                     "function_id": function_id,
#                     "name": symbol["name"],
#                     "file": str(file_path),
#                     "line_start": symbol.get("line_start"),
#                     "line_end": symbol.get("line_end"),
#                     "type": symbol.get("type"),
#                     "change_type": category
#                 })

#     return changed_functions


# # =========================================================
# # 8. FIND DIRECT AND TRANSITIVE IMPACTS USING BFS
# # =========================================================

# def find_affected_functions(
#     changed_functions,
#     reverse_graph,
#     function_index
# ):

#     queue = deque()

#     visited = set()
#     distances = {}

#     for item in changed_functions:

#         function_id = item["function_id"]

#         queue.append((function_id, 0))
#         visited.add(function_id)

#     while queue:

#         current, distance = queue.popleft()

#         callers = reverse_graph.get(
#             current,
#             set()
#         )

#         for caller in callers:

#             if caller in visited:
#                 continue

#             visited.add(caller)

#             distances[caller] = distance + 1

#             queue.append(
#                 (caller, distance + 1)
#             )

#     affected = []

#     for function_id, distance in distances.items():

#         function = function_index.get(function_id)

#         if not function:
#             continue

#         affected.append({
#             "function_id": function_id,
#             "name": function["name"],
#             "file": function["file"],
#             "line_start": function["line_start"],
#             "line_end": function["line_end"],
#             "distance": distance
#         })

#     affected.sort(
#         key=lambda item: (
#             item["distance"],
#             item["file"],
#             item["line_start"]
#         )
#     )

#     return affected


# # =========================================================
# # 9. MAIN PIPELINE
# # =========================================================

# # def main():

# #     parser = argparse.ArgumentParser(
# #         description="Static Dependency Impact Analyzer"
# #     )

# #     parser.add_argument(
# #         "--report",
# #         default="../output/symbol_analysis.json",
# #         help="Path to Phase 2 JSON report"
# #     )

# #     parser.add_argument(
# #         "--root",
# #         default="../../static_analysis_member_3/e-commerce",
# #         help="Project root directory"
# #     )

# #     parser.add_argument(
# #         "--output",
# #         default="../output/impact_report.json",
# #         help="Output JSON path"
# #     )

# #     args = parser.parse_args()

# #     project_root = Path(args.root).resolve()

# #     report_path = Path(args.report).resolve()

# #     with report_path.open(
# #         "r",
# #         encoding="utf-8"
# #     ) as file:

# #         phase2_report = json.load(file)

# #     # Step 1: Read changed symbols

# #     changed_functions = extract_changed_functions(
# #         phase2_report,
# #         project_root
# #     )

# #     # Step 2: Analyze the repository

# #     function_index, edges, unresolved_calls = (
# #         analyze_repository(project_root)
# #     )

# #     # Step 3: Build reverse graph

# #     reverse_graph = build_reverse_graph(edges)

# #     # Step 4: Find affected functions

# #     affected_functions = find_affected_functions(
# #         changed_functions,
# #         reverse_graph,
# #         function_index
# #     )

# #     # Step 5: Build final report

# #     output = {
# #         "base_commit": phase2_report.get("base_commit"),
# #         "head_commit": phase2_report.get("head_commit"),

# #         "changed_functions": changed_functions,

# #         "affected_functions": affected_functions,

# #         "dependency_edges_count": len(edges),

# #         "functions_analyzed": len(function_index),

# #         "unresolved_calls": unresolved_calls,

# #         "analysis_status": (
# #             "partial"
# #             if unresolved_calls
# #             else "complete"
# #         )
# #     }

# #     output_path = Path(args.output).resolve()

# #     with output_path.open(
# #         "w",
# #         encoding="utf-8"
# #     ) as file:

# #         json.dump(
# #             output,
# #             file,
# #             indent=4,
# #             ensure_ascii=False
# #         )

# #     print("\n========== DEPENDENCY ANALYSIS ==========")

# #     print(
# #         f"Functions analyzed: {len(function_index)}"
# #     )

# #     print(
# #         f"Dependency edges: {len(edges)}"
# #     )

# #     print(
# #         f"Changed functions: {len(changed_functions)}"
# #     )

# #     print(
# #         f"Potentially affected functions: "
# #         f"{len(affected_functions)}"
# #     )

# #     print(
# #         f"Unresolved calls: {len(unresolved_calls)}"
# #     )

# #     print(f"\nReport saved to: {output_path}")

# #     print("\n========== AFFECTED FUNCTIONS ==========")

# #     for function in affected_functions:

# #         print(
# #             f"\nFunction: {function['function_id']}"
# #         )

# #         print(
# #             f"File: {function['file']}"
# #         )

# #         print(
# #             f"Lines: {function['line_start']}"
# #             f"-{function['line_end']}"
# #         )

# #         print(
# #             f"Dependency distance: {function['distance']}"
# #         )


# # if __name__ == "__main__":
# #     main()


# def run_phase3(project_root, report_path, output_path):

#     project_root = Path(project_root).resolve()
#     report_path = Path(report_path).resolve()

#     with report_path.open("r", encoding="utf-8") as file:
#         phase2_report = json.load(file)

#     changed_functions = extract_changed_functions(
#         phase2_report,
#         project_root
#     )

#     function_index, edges, unresolved_calls = analyze_repository(
#         project_root
#     )

#     reverse_graph = build_reverse_graph(edges)

#     affected_functions = find_affected_functions(
#         changed_functions,
#         reverse_graph,
#         function_index
#     )

#     output = {
#         "base_commit": phase2_report.get("base_commit"),
#         "head_commit": phase2_report.get("head_commit"),
#         "changed_functions": changed_functions,
#         "affected_functions": affected_functions,
#         "dependency_edges_count": len(edges),
#         "functions_analyzed": len(function_index),
#         "unresolved_calls": unresolved_calls,
#         "analysis_status": (
#             "partial" if unresolved_calls else "complete"
#         )
#     }

#     output_path = Path(output_path)
#     output_path.parent.mkdir(parents=True, exist_ok=True)

#     with output_path.open("w", encoding="utf-8") as file:
#         json.dump(
#             output,
#             file,
#             indent=4,
#             ensure_ascii=False
#         )

#     print("Phase 3 completed.")
#     print(f"Functions analyzed: {len(function_index)}")
#     print(f"Dependency edges: {len(edges)}")
#     print(f"Affected functions: {len(affected_functions)}")
#     print(f"Unresolved calls: {len(unresolved_calls)}")

#     return output



import ast
import json
import argparse
import builtins

from pathlib import Path
from collections import defaultdict, deque


# =========================================================
# 1. GENERAL HELPERS
# =========================================================

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "site-packages",
    "node_modules",
    ".tox",
    "build",
    "dist"
}

# Use Python's builtins module explicitly.
# This avoids differences in how __builtins__ is represented.
BUILTINS = set(dir(builtins))


def get_module_name(file_path, project_root):

    relative_path = file_path.relative_to(project_root)

    module_path = relative_path.with_suffix("")

    parts = list(module_path.parts)

    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def get_python_files(project_root):

    files = []

    for path in project_root.rglob("*.py"):

        if any(part in IGNORED_DIRS for part in path.parts):
            continue

        files.append(path)

    return files


# =========================================================
# 2. FUNCTION DEFINITIONS EXTRACTION
# =========================================================

class CallCollector(ast.NodeVisitor):

    def __init__(self):

        self.calls = []

    def visit_Call(self, node):

        self.calls.append(node)

        self.generic_visit(node)

    # Do not attribute nested function calls to their parent.
    def visit_FunctionDef(self, node):
        return

    def visit_AsyncFunctionDef(self, node):
        return

    def visit_ClassDef(self, node):
        return


class DefinitionIndexer(ast.NodeVisitor):

    def __init__(self, module_name, file_path):

        self.module_name = module_name
        self.file_path = file_path

        self.class_stack = []
        self.function_stack = []

        self.functions = {}

    def visit_ClassDef(self, node):

        self.class_stack.append(node.name)

        for statement in node.body:
            self.visit(statement)

        self.class_stack.pop()

    def _visit_function(self, node):

        qualified_parts = (
            self.class_stack
            + self.function_stack
            + [node.name]
        )

        qualified_name = ".".join(qualified_parts)

        function_id = (
            f"{self.module_name}::{qualified_name}"
        )

        collector = CallCollector()

        for statement in node.body:
            collector.visit(statement)

        self.functions[function_id] = {
            "function_id": function_id,
            "name": node.name,
            "qualified_name": qualified_name,
            "module": self.module_name,
            "file": str(self.file_path),
            "line_start": node.lineno,
            "line_end": getattr(node, "end_lineno", node.lineno),
            "type": "function",
            "class_name": (
                self.class_stack[-1]
                if self.class_stack
                else None
            ),
            "calls": collector.calls
        }

        # Discover nested functions separately.
        self.function_stack.append(node.name)

        for statement in node.body:
            self.visit(statement)

        self.function_stack.pop()

    def visit_FunctionDef(self, node):

        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node):

        self._visit_function(node)


# =========================================================
# 3. IMPORT EXTRACTION AND RESOLUTION
# =========================================================

def resolve_import_module(
    imported_module,
    current_module,
    level,
    available_modules
):

    # Relative imports
    if level:

        current_package = current_module.split(".")[:-1]

        remove_count = level - 1

        if remove_count:
            current_package = current_package[:-remove_count]

        parts = current_package

        if imported_module:
            parts += imported_module.split(".")

        candidate = ".".join(parts)

        if candidate in available_modules:
            return candidate

        return None

    # Absolute imports
    if imported_module in available_modules:
        return imported_module

    # Example:
    # import calculator
    # may refer to src.calculator

    matches = [
        module
        for module in available_modules
        if module.endswith("." + imported_module)
        or module == imported_module
    ]

    if len(matches) == 1:
        return matches[0]

    return None


def extract_imports(
    tree,
    current_module,
    available_modules
):

    imported_symbols = {}
    module_aliases = {}

    for node in ast.walk(tree):

        if isinstance(node, ast.ImportFrom):

            imported_module = resolve_import_module(
                node.module or "",
                current_module,
                node.level,
                available_modules
            )

            if imported_module is None:
                continue

            for alias in node.names:

                local_name = alias.asname or alias.name

                possible_submodule = (
                    f"{imported_module}.{alias.name}"
                )

                if possible_submodule in available_modules:

                    module_aliases[local_name] = (
                        possible_submodule
                    )

                else:

                    imported_symbols[local_name] = (
                        imported_module,
                        alias.name
                    )

        elif isinstance(node, ast.Import):

            for alias in node.names:

                local_name = alias.asname or alias.name.split(".")[0]

                imported_module = resolve_import_module(
                    alias.name,
                    current_module,
                    0,
                    available_modules
                )

                if imported_module:

                    module_aliases[local_name] = (
                        imported_module
                    )

    return imported_symbols, module_aliases


# =========================================================
# 4. CALL RESOLUTION
# =========================================================

def get_attribute_parts(node):

    if isinstance(node, ast.Name):
        return [node.id]

    if isinstance(node, ast.Attribute):

        return (
            get_attribute_parts(node.value)
            + [node.attr]
        )

    return []


def is_builtin_call(call_node):
    """
    Check whether a call is a Python built-in function.

    Examples:
        print()
        len()
        isinstance()
    """

    if isinstance(call_node.func, ast.Name):
        return call_node.func.id in BUILTINS

    return False


def resolve_call(
    call_node,
    caller,
    imported_symbols,
    module_aliases,
    function_index
):

    function = call_node.func

    module = caller["module"]
    caller_name = caller["qualified_name"]

    # ---------------------------------------
    # Case 1: multiply()
    # ---------------------------------------

    if isinstance(function, ast.Name):

        name = function.id

        # Imported function
        if name in imported_symbols:

            target_module, target_name = (
                imported_symbols[name]
            )

            return f"{target_module}::{target_name}"

        # Function in the same class
        if caller["class_name"]:

            class_target = (
                f"{module}::"
                f"{caller['class_name']}.{name}"
            )

            if class_target in function_index:
                return class_target

        # Function in the same module
        local_target = f"{module}::{name}"

        if local_target in function_index:
            return local_target

        # Nested function in the same scope
        if "." in caller_name:

            parent_scope = caller_name.rsplit(".", 1)[0]

            nested_target = (
                f"{module}::{parent_scope}.{name}"
            )

            if nested_target in function_index:
                return nested_target

        return None

    # ---------------------------------------
    # Case 2: calculator.multiply()
    # ---------------------------------------

    if isinstance(function, ast.Attribute):

        parts = get_attribute_parts(function)

        if len(parts) < 2:
            return None

        root = parts[0]
        remaining = parts[1:]

        # Module alias
        if root in module_aliases:

            target_module = module_aliases[root]

            target_name = ".".join(remaining)

            return f"{target_module}::{target_name}"

        # Imported class alias: C.method()
        if root in imported_symbols:

            target_module, target_name = (
                imported_symbols[root]
            )

            full_name = ".".join(
                [target_name] + remaining
            )

            return f"{target_module}::{full_name}"

        # self.method() or cls.method()
        if root in {"self", "cls"} and caller["class_name"]:

            method_name = remaining[-1]

            return (
                f"{module}::"
                f"{caller['class_name']}.{method_name}"
            )

        # ClassName.method()
        class_target = (
            f"{module}::{root}.{'.'.join(remaining)}"
        )

        if class_target in function_index:
            return class_target

    return None


# =========================================================
# 5. BUILD FUNCTION INDEX AND DEPENDENCY EDGES
# =========================================================

def analyze_repository(project_root):

    python_files = get_python_files(project_root)

    parsed_files = {}
    available_modules = set()

    # First pass: parse all files and discover modules.

    for file_path in python_files:

        try:

            source = file_path.read_text(
                encoding="utf-8"
            )

            tree = ast.parse(
                source,
                filename=str(file_path)
            )

            module_name = get_module_name(
                file_path,
                project_root
            )

            parsed_files[file_path] = {
                "tree": tree,
                "module": module_name
            }

            available_modules.add(module_name)

        except (SyntaxError, UnicodeDecodeError, OSError):
            continue

    # Second pass: extract all function definitions.

    function_index = {}

    for file_path, data in parsed_files.items():

        indexer = DefinitionIndexer(
            data["module"],
            file_path
        )

        indexer.visit(data["tree"])

        function_index.update(indexer.functions)

    # Third pass: extract imports and resolve calls.

    edges = set()
    unresolved_calls = []
    ignored_builtin_calls = 0

    for file_path, data in parsed_files.items():

        module_name = data["module"]
        tree = data["tree"]

        imported_symbols, module_aliases = extract_imports(
            tree,
            module_name,
            available_modules
        )

        file_functions = [
            function
            for function in function_index.values()
            if function["file"] == str(file_path)
        ]

        for caller in file_functions:

            for call_node in caller["calls"]:

                target = resolve_call(
                    call_node,
                    caller,
                    imported_symbols,
                    module_aliases,
                    function_index
                )

                if target:

                    edges.add(
                        (caller["function_id"], target)
                    )

                else:

                    # Ignore Python built-in calls.
                    # They are not dependencies inside the repository.

                    if is_builtin_call(call_node):

                        ignored_builtin_calls += 1
                        continue

                    expression = ast.unparse(
                        call_node.func
                    )

                    unresolved_calls.append({
                        "caller": caller["function_id"],
                        "file": caller["file"],
                        "line": call_node.lineno,
                        "call": expression
                    })

    return (
        function_index,
        edges,
        unresolved_calls,
        ignored_builtin_calls
    )


# =========================================================
# 6. BUILD REVERSE DEPENDENCY GRAPH
# =========================================================

def build_reverse_graph(edges):

    reverse_graph = defaultdict(set)

    for caller, callee in edges:

        reverse_graph[callee].add(caller)

    return reverse_graph


# =========================================================
# 7. READ PHASE 2 CHANGED SYMBOLS
# =========================================================

def extract_changed_functions(report, project_root):

    changed_functions = []

    for result in report.get("results", []):

        file_path = Path(result["file"])

        if not file_path.is_absolute():
            file_path = project_root / file_path

        file_path = file_path.resolve()

        try:

            module_name = get_module_name(
                file_path,
                project_root
            )

        except ValueError:
            continue

        symbols = result.get("symbols", {})

        for category in ["added", "modified", "deleted"]:

            for symbol in symbols.get(category, []):

                qualified_name = symbol.get(
                    "qualified_name",
                    symbol["name"]
                )

                function_id = (
                    f"{module_name}::{qualified_name}"
                )

                changed_functions.append({
                    "function_id": function_id,
                    "name": symbol["name"],
                    "file": str(file_path),
                    "line_start": symbol.get("line_start"),
                    "line_end": symbol.get("line_end"),
                    "type": symbol.get("type"),
                    "change_type": category
                })

    return changed_functions


# =========================================================
# 8. FIND DIRECT AND TRANSITIVE IMPACTS USING BFS
# =========================================================

def find_affected_functions(
    changed_functions,
    reverse_graph,
    function_index
):

    queue = deque()

    visited = set()
    distances = {}

    for item in changed_functions:

        function_id = item["function_id"]

        queue.append((function_id, 0))
        visited.add(function_id)

    while queue:

        current, distance = queue.popleft()

        callers = reverse_graph.get(
            current,
            set()
        )

        for caller in callers:

            if caller in visited:
                continue

            visited.add(caller)

            distances[caller] = distance + 1

            queue.append(
                (caller, distance + 1)
            )

    affected = []

    for function_id, distance in distances.items():

        function = function_index.get(function_id)

        if not function:
            continue

        affected.append({
            "function_id": function_id,
            "name": function["name"],
            "file": function["file"],
            "line_start": function["line_start"],
            "line_end": function["line_end"],
            "distance": distance
        })

    affected.sort(
        key=lambda item: (
            item["distance"],
            item["file"],
            item["line_start"]
        )
    )

    return affected


# =========================================================
# 9. MAIN PIPELINE
# =========================================================

# def main():

#     parser = argparse.ArgumentParser(
#         description="Static Dependency Impact Analyzer"
#     )

#     parser.add_argument(
#         "--report",
#         default="../output/symbol_analysis.json",
#         help="Path to Phase 2 JSON report"
#     )

#     parser.add_argument(
#         "--root",
#         default="../../static_analysis_member_3/e-commerce",
#         help="Project root directory"
#     )

#     parser.add_argument(
#         "--output",
#         default="../output/impact_report.json",
#         help="Output JSON path"
#     )

#     args = parser.parse_args()

#     project_root = Path(args.root).resolve()

#     report_path = Path(args.report).resolve()

#     with report_path.open(
#         "r",
#         encoding="utf-8"
#     ) as file:

#         phase2_report = json.load(file)

#     # Step 1: Read changed symbols

#     changed_functions = extract_changed_functions(
#         phase2_report,
#         project_root
#     )

#     # Step 2: Analyze the repository

#     function_index, edges, unresolved_calls = (
#         analyze_repository(project_root)
#     )

#     # Step 3: Build reverse graph

#     reverse_graph = build_reverse_graph(edges)

#     # Step 4: Find affected functions

#     affected_functions = find_affected_functions(
#         changed_functions,
#         reverse_graph,
#         function_index
#     )

#     # Step 5: Build final report

#     output = {
#         "base_commit": phase2_report.get("base_commit"),
#         "head_commit": phase2_report.get("head_commit"),

#         "changed_functions": changed_functions,

#         "affected_functions": affected_functions,

#         "dependency_edges_count": len(edges),

#         "functions_analyzed": len(function_index),

#         "unresolved_calls": unresolved_calls,

#         "analysis_status": (
#             "partial"
#             if unresolved_calls
#             else "complete"
#         )
#     }

#     output_path = Path(args.output).resolve()

#     with output_path.open(
#         "w",
#         encoding="utf-8"
#     ) as file:

#         json.dump(
#             output,
#             file,
#             indent=4,
#             ensure_ascii=False
#         )

#     print("\n========== DEPENDENCY ANALYSIS ==========")

#     print(
#         f"Functions analyzed: {len(function_index)}"
#     )

#     print(
#         f"Dependency edges: {len(edges)}"
#     )

#     print(
#         f"Changed functions: {len(changed_functions)}"
#     )

#     print(
#         f"Potentially affected functions: "
#         f"{len(affected_functions)}"
#     )

#     print(
#         f"Unresolved calls: {len(unresolved_calls)}"
#     )

#     print(f"\nReport saved to: {output_path}")

#     print("\n========== AFFECTED FUNCTIONS ==========")

#     for function in affected_functions:

#         print(
#             f"\nFunction: {function['function_id']}"
#         )

#         print(
#             f"File: {function['file']}"
#         )

#         print(
#             f"Lines: {function['line_start']}"
#             f"-{function['line_end']}"
#         )

#         print(
#             f"Dependency distance: {function['distance']}"
#         )


# if __name__ == "__main__":
#     main()


def run_phase3(project_root, report_path, output_path):

    project_root = Path(project_root).resolve()
    report_path = Path(report_path).resolve()

    with report_path.open("r", encoding="utf-8") as file:
        phase2_report = json.load(file)

    changed_functions = extract_changed_functions(
        phase2_report,
        project_root
    )

    (
        function_index,
        edges,
        unresolved_calls,
        ignored_builtin_calls
    ) = analyze_repository(project_root)

    reverse_graph = build_reverse_graph(edges)

    affected_functions = find_affected_functions(
        changed_functions,
        reverse_graph,
        function_index
    )

    output = {
        "base_commit": phase2_report.get("base_commit"),
        "head_commit": phase2_report.get("head_commit"),
        "changed_functions": changed_functions,
        "affected_functions": affected_functions,
        "dependency_edges_count": len(edges),
        "functions_analyzed": len(function_index),
        "unresolved_calls": unresolved_calls,
        "ignored_builtin_calls_count": ignored_builtin_calls,
        "analysis_status": (
            "partial" if unresolved_calls else "complete"
        )
    }

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Phase 3 completed.")
    print(f"Functions analyzed: {len(function_index)}")
    print(f"Dependency edges: {len(edges)}")
    print(f"Affected functions: {len(affected_functions)}")
    print(f"Ignored built-in calls: {ignored_builtin_calls}")
    print(f"Unresolved calls: {len(unresolved_calls)}")

    return output
