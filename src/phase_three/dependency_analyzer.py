
import ast
import json
import builtins
import time

from pathlib import Path
from collections import Counter, defaultdict, deque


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
    "dist",
    ".mypy_cache",
    ".pytest_cache",
}

BUILTINS = set(dir(builtins))

BUILTIN_METHODS = {
    name
    for kind in (str, bytes, list, dict, set, tuple, int, float)
    for name in dir(kind)
}

# Test inputs, not importable source. Changes to them are handled in Phase 4.
TEST_DATA_PREFIX = ("tests", "data")

# Unresolved categories that may hide an internal dependency.
BLOCKING_CATEGORIES = {
    "internal_unresolved",
    "dynamic_dispatch",
    "import_alias_failure",
    "unsupported_construct",
}


def get_module_name(file_path, project_root):
    """Convert a Python file path into its module name."""

    relative_path = file_path.relative_to(project_root)
    module_path = relative_path.with_suffix("")

    parts = list(module_path.parts)

    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def get_python_files(project_root):
    """Return Python files inside the project."""

    files = []

    for path in project_root.rglob("*.py"):

        relative_parts = path.relative_to(project_root).parts

        if any(part in IGNORED_DIRS for part in relative_parts):
            continue

        files.append(path)

    return sorted(files)


# =========================================================
# 2. FUNCTION DEFINITIONS EXTRACTION
# =========================================================

class CallCollector(ast.NodeVisitor):
    """Collect calls, references and local bindings of one function only."""

    def __init__(self):
        self.calls = []
        self.references = []
        self.assignments = []
        self.imports = []

    def visit_Call(self, node):
        self.calls.append(node)

        # The callee itself is handled as a call, not as a reference.
        if isinstance(node.func, ast.Attribute):
            self.visit(node.func.value)
        elif not isinstance(node.func, ast.Name):
            self.visit(node.func)

        for argument in [*node.args, *node.keywords]:
            self.visit(argument)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self.references.append(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load) and get_attribute_parts(node):
            self.references.append(node)
        else:
            self.visit(node.value)

    def visit_Assign(self, node):
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.assignments.append((target.id, node.value))
        self.generic_visit(node)

    def visit_Import(self, node):
        self.imports.append(node)

    def visit_ImportFrom(self, node):
        self.imports.append(node)

    def visit_FunctionDef(self, node):
        return

    def visit_AsyncFunctionDef(self, node):
        return

    def visit_ClassDef(self, node):
        return


def is_fixture(node):
    """Return (is_pytest_fixture, is_autouse)."""

    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = call.func if call else decorator
        parts = get_attribute_parts(target)

        if parts and parts[-1] == "fixture":
            autouse = bool(call) and any(
                keyword.arg == "autouse"
                and getattr(keyword.value, "value", False) is True
                for keyword in call.keywords
            )
            return True, autouse

    return False, False


class DefinitionIndexer(ast.NodeVisitor):

    def __init__(self, module_name, file_path):

        self.module_name = module_name
        self.file_path = file_path

        self.class_stack = []
        self.class_marks = []
        self.function_stack = []

        self.functions = {}
        self.classes = {}

    def visit_ClassDef(self, node):

        self.class_stack.append(node.name)
        qualified_name = ".".join(self.class_stack)
        class_id = f"{self.module_name}::{qualified_name}"

        self.classes[class_id] = {
            "class_id": class_id,
            "module": self.module_name,
            "file": str(self.file_path),
            "bases": node.bases,
        }

        self.class_marks.append(usefixtures_names(node))

        for statement in node.body:
            self.visit(statement)

        self.class_marks.pop()
        self.class_stack.pop()

    def _visit_function(self, node):

        qualified_parts = (
            self.class_stack
            + self.function_stack
            + [node.name]
        )

        qualified_name = ".".join(qualified_parts)

        function_id = f"{self.module_name}::{qualified_name}"

        collector = CallCollector()

        for statement in [*node.decorator_list, *node.body]:
            collector.visit(statement)

        arguments = node.args
        parameters = [
            argument.arg
            for argument in [
                *arguments.posonlyargs,
                *arguments.args,
                *arguments.kwonlyargs,
                arguments.vararg,
                arguments.kwarg,
            ]
            if argument
        ]
        fixture, autouse = is_fixture(node)
        class_marks = set().union(set(), *self.class_marks)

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
            "class_qualified_name": ".".join(self.class_stack),
            "calls": collector.calls,
            "references": collector.references,
            "assignments": collector.assignments,
            "local_imports": collector.imports,
            "parameters": parameters,
            "function_scope": list(self.function_stack),
            "is_fixture": fixture,
            "is_autouse": autouse,
            "requested_fixtures": (
                requested_fixtures(node, collector.calls) | class_marks
            ),
            "node": node,
        }

        self.function_stack.append(node.name)

        for statement in node.body:
            self.visit(statement)

        self.function_stack.pop()

    def visit_FunctionDef(self, node):
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node):
        self._visit_function(node)


def usefixtures_names(node):
    """Names in @pytest.mark.usefixtures("a", "b") on a function or class."""

    names = set()

    for decorator in node.decorator_list:
        if (
            isinstance(decorator, ast.Call)
            and get_attribute_parts(decorator.func)[-1:] == ["usefixtures"]
        ):
            names.update(
                argument.value for argument in decorator.args
                if isinstance(argument, ast.Constant)
                and isinstance(argument.value, str)
            )

    return names


def requested_fixtures(node, calls):
    """Fixtures asked for by name instead of by parameter."""

    names = usefixtures_names(node)

    for call in calls:
        if (
            get_attribute_parts(call.func)[-1:] == ["getfixturevalue"]
            and call.args
            and isinstance(call.args[0], ast.Constant)
        ):
            names.add(call.args[0].value)

    return names


def find_unsupported_constructs(tree):
    """
    (line, text, reason) for constructs whose targets are not known statically.

    Scans the whole module, so module-level and class-body code is included.
    """

    found = []

    for node in ast.walk(tree):

        if isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                found.append((node.lineno, node.module or ".",
                              "wildcard_import"))

        elif isinstance(node, ast.Assign):
            if any(
                isinstance(t, ast.Name) and t.id == "pytest_plugins"
                for t in node.targets
            ):
                found.append((node.lineno, "pytest_plugins", "pytest_plugins"))

            elif any(
                isinstance(t, ast.Name) and t.id == "pytestmark"
                for t in node.targets
            ) and "usefixtures" in ast.dump(node.value):
                found.append((node.lineno, "pytestmark", "module_usefixtures"))

        elif isinstance(node, ast.Call):
            parts = get_attribute_parts(node.func)
            name = parts[-1] if parts else ""

            if parts in (["eval"], ["exec"]):
                found.append((node.lineno, name, "eval_exec"))

            elif name in {"__import__", "import_module"}:
                found.append((node.lineno, name, "dynamic_import"))

            elif name == "getfixturevalue" and not (
                node.args and isinstance(node.args[0], ast.Constant)
            ):
                found.append((node.lineno, name, "dynamic_fixture"))

            elif name == "parametrize" and any(
                keyword.arg == "indirect"
                and getattr(keyword.value, "value", True) is not False
                for keyword in node.keywords
            ):
                found.append((node.lineno, name, "indirect_fixture"))

    return found


def stores_its_argument(node):
    """True when a decorator keeps a reference to the function it receives."""

    parameters = {
        argument.arg
        for child in ast.walk(node)
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
        for argument in child.args.args
    }

    def is_parameter(value):
        return isinstance(value, ast.Name) and value.id in parameters

    for child in ast.walk(node):

        if isinstance(child, ast.Assign) and is_parameter(child.value):
            if any(isinstance(t, ast.Subscript) for t in child.targets):
                return True

        if (
            isinstance(child, ast.Call)
            and get_attribute_parts(child.func)[-1:]
            in (["append"], ["add"], ["register"], ["setdefault"])
            and any(is_parameter(argument) for argument in child.args)
        ):
            return True

    return False


# =========================================================
# 3. IMPORT EXTRACTION AND RESOLUTION
# =========================================================

def resolve_import_module(
    imported_module,
    current_module,
    level,
    available_modules,
    is_package=False,
    packages=frozenset(),
):
    """Resolve internal absolute and relative imports."""

    if level:

        current_package = current_module.split(".")

        # For __init__.py the module name already is the package.
        if not is_package:
            current_package = current_package[:-1]

        remove_count = level - 1

        if remove_count:
            current_package = current_package[:-remove_count]

        parts = list(current_package)

        if imported_module:
            parts.extend(imported_module.split("."))

        candidate = ".".join(parts)

        if candidate in available_modules:
            return candidate

        return None

    if imported_module in available_modules:
        return imported_module

    # "src.black" may be imported as "black" because "src" is not a package.
    # A match below a real package (pkg.sub.tokenize for "tokenize") is not.
    matches = [
        module
        for module in available_modules
        if module.endswith("." + imported_module)
        and module[: -len(imported_module) - 1] not in packages
    ]

    if len(matches) == 1:
        return matches[0]

    return None


def extract_imports(
    tree,
    current_module,
    available_modules,
    is_package=False,
    packages=frozenset(),
):
    """
    Extract module-level imports.

    Returns:
        imported_symbols:
            Internal imported function/class aliases.

        module_aliases:
            Internal module aliases.

        external_symbols:
            Imported names from external modules.

        external_module_aliases:
            External module aliases.
    """

    imported_symbols = {}
    module_aliases = {}

    external_symbols = set()
    external_module_aliases = set()

    class ImportCollector(ast.NodeVisitor):

        def visit_FunctionDef(self, node):
            return

        def visit_AsyncFunctionDef(self, node):
            return

        def visit_ClassDef(self, node):
            return

        def visit_ImportFrom(self, node):

            imported_module = resolve_import_module(
                node.module or "",
                current_module,
                node.level,
                available_modules,
                is_package,
                packages,
            )

            for alias in node.names:

                if alias.name == "*":
                    continue

                local_name = alias.asname or alias.name

                # Internal import.
                if imported_module:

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
                            alias.name,
                        )

                # External import.
                else:

                    external_symbols.add(local_name)

        def visit_Import(self, node):

            for alias in node.names:

                if alias.asname:

                    local_name = alias.asname
                    imported_name = alias.name

                else:

                    local_name = alias.name.split(".")[0]
                    imported_name = local_name

                imported_module = resolve_import_module(
                    imported_name,
                    current_module,
                    0,
                    available_modules,
                    packages=packages,
                )

                if imported_module:

                    module_aliases[local_name] = imported_module

                else:

                    external_module_aliases.add(local_name)

    collector = ImportCollector()
    collector.visit(tree)

    return (
        imported_symbols,
        module_aliases,
        external_symbols,
        external_module_aliases,
    )


# =========================================================
# 4. CALL RESOLUTION
# =========================================================

def get_attribute_parts(node):

    if isinstance(node, ast.Name):
        return [node.id]

    if isinstance(node, ast.Attribute):

        base = get_attribute_parts(node.value)

        # "Path(x).resolve" is not the bare name "resolve".
        return base + [node.attr] if base else []

    return []


def is_builtin_call(call_node):

    return (
        isinstance(call_node.func, ast.Name)
        and call_node.func.id in BUILTINS
    )


def is_builtin_attribute_call(call_node):
    """
    Detect methods called directly on known built-in literals.

    Examples:
        ''.join(items)
        [].append(item)
        {}.get(key)
    """

    function = call_node.func

    if not isinstance(function, ast.Attribute):
        return False

    receiver = function.value

    if isinstance(receiver, ast.Constant):

        return isinstance(
            receiver.value,
            (str, bytes, int, float, bool, type(None)),
        )

    if isinstance(receiver, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return True

    return False


def validate_target(target_id, function_index):

    if target_id in function_index:
        return target_id

    return None


def resolve_module_attribute(
    parts,
    module_aliases,
    available_modules,
):

    if not parts:
        return None

    root = parts[0]

    if root not in module_aliases:
        return None

    base_module = module_aliases[root]

    combined_parts = (
        base_module.split(".")
        + parts[1:]
    )

    for index in range(len(combined_parts), 0, -1):

        candidate_module = ".".join(
            combined_parts[:index]
        )

        if candidate_module in available_modules:

            target_name = ".".join(
                combined_parts[index:]
            )

            if target_name:
                return f"{candidate_module}::{target_name}"

    return None


def method_resolution(class_id, name, hierarchy):
    """Find a method on a class or its internal base classes."""

    queue, seen = deque([class_id]), set()

    while queue:
        current = queue.popleft()

        if current in seen:
            continue

        seen.add(current)
        candidate = f"{current}.{name}"

        if candidate in hierarchy["functions"]:
            return candidate

        queue.extend(hierarchy["bases"].get(current, []))

    return None


def has_external_base(class_id, hierarchy):
    """True when the class or an internal ancestor extends external code."""

    queue, seen = [class_id], set()

    while queue:
        current = queue.pop()

        if current in hierarchy["external_base"]:
            return True

        if current not in seen:
            seen.add(current)
            queue.extend(hierarchy["bases"].get(current, []))

    return False


def descendants(class_id, hierarchy):

    queue, seen = deque(hierarchy["subclasses"].get(class_id, [])), []

    while queue:
        current = queue.popleft()

        if current not in seen:
            seen.append(current)
            queue.extend(hierarchy["subclasses"].get(current, []))

    return seen


def dispatch_targets(class_id, name, hierarchy):
    """self.name(): inherited definition plus every possible override."""

    targets = []
    inherited = method_resolution(class_id, name, hierarchy)

    if inherited:
        targets.append(inherited)

    for subclass in descendants(class_id, hierarchy):
        candidate = f"{subclass}.{name}"

        if candidate in hierarchy["functions"]:
            targets.append(candidate)

    return targets


def resolve_symbol(parts, scope, hierarchy):
    """Resolve a dotted name to an internal function or class id, or None."""

    if not parts:
        return None

    module = scope["module"]
    root, remaining = parts[0], parts[1:]
    known = lambda item: (
        item in hierarchy["functions"] or item in hierarchy["classes"]
    )
    candidate = None

    if root in scope["module_aliases"]:
        candidate = resolve_module_attribute(
            parts,
            scope["module_aliases"],
            scope["available_modules"],
        )

    elif root in scope["imported_symbols"]:
        target_module, target_name = scope["imported_symbols"][root]
        candidate = (
            f"{target_module}::{'.'.join([target_name] + remaining)}"
        )

    elif root not in scope["local_names"]:
        # Lexical function scopes, then module level. Class bodies are not
        # visible to bare names in Python.
        function_scope = scope["function_scope"]

        for depth in range(len(function_scope), -1, -1):
            prefix = scope["scope_prefix"][:depth]
            item = f"{module}::{'.'.join(prefix + parts)}"

            if known(item):
                return item

    if candidate is None:
        return None

    if known(candidate):
        return candidate

    # Inherited method called through a class name.
    owner, _, name = candidate.rpartition(".")

    if owner in hierarchy["classes"]:
        return method_resolution(owner, name, hierarchy)

    # Re-exported name, possibly through several packages:
    # "from pkg import X" where pkg imports X from a module that imports it.
    seen = set()

    while candidate not in seen:
        seen.add(candidate)
        target_module, _, name = candidate.partition("::")
        exported = hierarchy["exports"].get(target_module, {})
        head, _, tail = name.partition(".")

        if head not in exported:
            return None

        origin_module, origin_name = exported[head]
        item = ".".join(filter(None, [origin_name, tail]))
        candidate = f"{origin_module}::{item}"

        if known(candidate):
            return candidate

    return None


def resolve_call(call_node, caller, scope, hierarchy):
    """
    Returns:
        targets
        candidate_id
        category   (None when the call is resolved)
        reason
    """

    function = call_node.func
    module = scope["module"]
    class_name = caller.get("class_qualified_name")
    class_id = f"{module}::{class_name}" if class_name else None

    def resolved(targets, reason):
        expanded = []

        for target in targets:
            expanded.append(target)

            if target in hierarchy["classes"]:
                constructor = method_resolution(
                    target, "__init__", hierarchy
                )

                if constructor:
                    expanded.append(constructor)

        return expanded, expanded[0], None, reason

    def unresolved(category, reason, candidate=None):
        return [], candidate, category, reason

    # -----------------------------------------------------
    # super().method()
    # -----------------------------------------------------

    if (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Call)
        and isinstance(function.value.func, ast.Name)
        and function.value.func.id == "super"
    ):

        for base in hierarchy["bases"].get(class_id, []):
            target = method_resolution(base, function.attr, hierarchy)

            if target:
                return resolved([target], "super_method")

        return unresolved("external", "super_of_external_base")

    parts = get_attribute_parts(function)

    if not parts:

        if isinstance(function, ast.Attribute):
            name = function.attr
            receiver = function.value

            # ExternalClass().method()
            if isinstance(receiver, ast.Call):
                owner = get_attribute_parts(receiver.func)

                # InternalClass().method()
                owner_id = resolve_symbol(owner, scope, hierarchy)

                if owner_id in hierarchy["classes"]:
                    targets = dispatch_targets(owner_id, name, hierarchy)

                    if targets:
                        return resolved(targets, "constructed_instance")

                if owner and owner[0] in (
                    scope["external_symbols"]
                    | scope["external_module_aliases"]
                ):
                    return unresolved("external", "external_instance")

            if name in hierarchy["method_names"]:
                return unresolved(
                    "internal_unresolved", "unknown_receiver"
                )

            return unresolved("external", "external_or_builtin_method")

        return unresolved("unsupported_construct", "unsupported_call")

    root = parts[0]
    name = parts[-1]

    # -----------------------------------------------------
    # self.method() / cls.method()
    # -----------------------------------------------------

    if root in {"self", "cls"} and class_id and len(parts) == 2:

        targets = dispatch_targets(class_id, name, hierarchy)
        candidate = f"{class_id}.{name}"

        if targets:
            return resolved(targets, "self_method")

        if has_external_base(class_id, hierarchy):
            return unresolved("external", "inherited_from_external_base")

        # An attribute holding a callable.
        return unresolved("dynamic_dispatch", "callable_attribute", candidate)

    # -----------------------------------------------------
    # variable = ClassName(); variable.method()
    # -----------------------------------------------------

    if root in scope["instance_types"] and len(parts) == 2:

        targets = dispatch_targets(
            scope["instance_types"][root], name, hierarchy
        )

        if targets:
            return resolved(targets, "local_instance_method")

    target = resolve_symbol(parts, scope, hierarchy)

    if target:
        return resolved([target], "resolved_name")

    # -----------------------------------------------------
    # Unresolved: say why
    # -----------------------------------------------------

    if root in scope["external_symbols"]:
        return unresolved("external", "external_import")

    if root in scope["external_module_aliases"]:
        return unresolved("external", "external_module")

    # "module.CONSTANT.method()" is a call on a value, not a missing import.
    value_method = len(parts) > 2 and name not in hierarchy["method_names"]

    if value_method and (
        root in scope["imported_symbols"] or root in scope["module_aliases"]
    ):
        return unresolved("external", "method_of_imported_value")

    if root in scope["imported_symbols"]:
        target_module, target_name = scope["imported_symbols"][root]
        candidate = f"{target_module}::{'.'.join([target_name] + parts[1:])}"

        return unresolved(
            "import_alias_failure", "imported_name_not_found", candidate
        )

    if root in scope["module_aliases"]:
        candidate = resolve_module_attribute(
            parts, scope["module_aliases"], scope["available_modules"]
        )

        return unresolved(
            "import_alias_failure", "module_attribute_not_found", candidate
        )

    if len(parts) == 1:

        if root in scope["local_names"]:
            return unresolved("dynamic_dispatch", "call_of_local_variable")

        if root in BUILTINS:
            return unresolved("builtin", "builtin")

        return unresolved(
            "internal_unresolved", "unresolved_name", f"{module}::{root}"
        )

    # Unknown receiver. It can only reach internal code when some internal
    # class defines a method with this name.
    if name in hierarchy["method_names"] and name not in BUILTIN_METHODS:
        return unresolved(
            "internal_unresolved",
            "unresolved_attribute",
            f"{module}::{'.'.join(parts)}",
        )

    return unresolved(
        "external",
        "external_or_builtin_method",
        f"{module}::{'.'.join(parts)}",
    )


def resolve_getattr(call_node, caller, hierarchy):
    """
    getattr(self, f"visit_{x}") targets every method with that prefix.

    Returns None when the call is not dynamic, [] when it cannot be resolved.
    """

    if not (
        isinstance(call_node.func, ast.Name)
        and call_node.func.id == "getattr"
        and len(call_node.args) >= 2
    ):
        return None

    receiver, attribute = call_node.args[0], call_node.args[1]

    if isinstance(attribute, ast.Constant):
        return None

    class_name = caller.get("class_qualified_name")

    if not (
        isinstance(receiver, ast.Name)
        and receiver.id == "self"
        and class_name
        and isinstance(attribute, ast.JoinedStr)
        and attribute.values
        and isinstance(attribute.values[0], ast.Constant)
    ):
        return []

    prefix = attribute.values[0].value
    class_id = f"{caller['module']}::{class_name}"
    targets = []

    for owner in [class_id, *descendants(class_id, hierarchy)]:
        start = f"{owner}.{prefix}"
        targets.extend(
            item for item in hierarchy["functions"] if item.startswith(start)
        )

    return sorted(targets)


def fixture_edges(function_index):
    """Pytest injects fixtures by parameter name (module or conftest.py)."""

    fixtures = [f for f in function_index.values() if f["is_fixture"]]
    edges = set()

    def visible(fixture, test):
        if fixture["module"] == test["module"]:
            return True

        path = Path(fixture["file"])

        return (
            path.name == "conftest.py"
            and path.parent in Path(test["file"]).parents
        )

    for function in function_index.values():

        is_test = function["name"].startswith("test_")

        if not (is_test or function["is_fixture"]):
            continue

        for fixture in fixtures:

            if fixture is function or not visible(fixture, function):
                continue

            if (
                fixture["name"] in function["parameters"]
                or fixture["name"] in function.get("requested_fixtures", ())
                or (is_test and fixture["is_autouse"])
            ):
                edges.add(
                    (function["function_id"], fixture["function_id"])
                )

    return edges


# =========================================================
# 5. BUILD FUNCTION INDEX AND DEPENDENCY EDGES
# =========================================================

def analyze_repository(project_root, removed_modules=()):

    python_files = get_python_files(project_root)

    parsed_files = {}
    available_modules = set()
    packages = set()
    skipped_files = []

    unresolved_calls = []

    ignored_builtin_calls = 0
    ignored_external_calls = 0

    # -----------------------------------------------------
    # First pass: parse files and discover modules.
    # -----------------------------------------------------

    for file_path in python_files:

        relative = file_path.relative_to(project_root)

        if relative.parts[:2] == TEST_DATA_PREFIX:
            skipped_files.append({
                "file": relative.as_posix(),
                "reason": "test_data_fixture",
                "affects_completeness": False,
            })
            continue

        try:

            source = file_path.read_text(
                encoding="utf-8"
            )

            tree = ast.parse(
                source,
                filename=str(file_path),
            )

        except (SyntaxError, UnicodeDecodeError, OSError) as error:

            skipped_files.append({
                "file": relative.as_posix(),
                "reason": f"could_not_be_parsed: {type(error).__name__}",
                "affects_completeness": True,
            })
            continue

        module_name = get_module_name(
            file_path,
            project_root,
        )

        if not module_name:
            continue

        is_package = file_path.name == "__init__.py"

        parsed_files[file_path] = {
            "tree": tree,
            "module": module_name,
            "is_package": is_package,
        }

        available_modules.add(module_name)

        if is_package:
            packages.add(module_name)

    # Importers of a moved or deleted module still refer to internal code.
    available_modules.update(removed_modules)

    # -----------------------------------------------------
    # Second pass: index functions, classes and imports.
    # -----------------------------------------------------

    function_index = {}
    class_index = {}
    imports = {}

    for file_path, data in parsed_files.items():

        indexer = DefinitionIndexer(
            data["module"],
            file_path,
        )

        indexer.visit(data["tree"])

        function_index.update(indexer.functions)
        class_index.update(indexer.classes)

        imports[data["module"]] = extract_imports(
            data["tree"],
            data["module"],
            available_modules,
            data["is_package"],
            packages,
        )

        # Module-level aliases such as "FileMode = Mode".
        for node in data["tree"].body:

            if not (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Name)
            ):
                continue

            symbols = imports[data["module"]][0]
            origin = symbols.get(
                node.value.id, (data["module"], node.value.id)
            )

            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols[target.id] = origin

    def module_scope(module_name):
        symbols, aliases, external, external_aliases = imports[module_name]

        return {
            "module": module_name,
            "imported_symbols": dict(symbols),
            "module_aliases": dict(aliases),
            "external_symbols": set(external),
            "external_module_aliases": set(external_aliases),
            "available_modules": available_modules,
            "local_names": set(),
            "instance_types": {},
            "function_scope": [],
            "scope_prefix": [],
        }

    hierarchy = {
        "functions": function_index,
        "classes": class_index,
        "exports": {name: value[0] for name, value in imports.items()},
        "method_names": {
            f["name"] for f in function_index.values() if f["class_name"]
        },
        "bases": defaultdict(list),
        "subclasses": defaultdict(list),
        "external_base": set(),
    }

    edges = set()

    for class_id, data in class_index.items():

        scope = module_scope(data["module"])

        for base in data["bases"]:

            if isinstance(base, ast.Subscript):
                base = base.value

            target = resolve_symbol(
                get_attribute_parts(base), scope, hierarchy
            )

            if target in class_index:
                hierarchy["bases"][class_id].append(target)
                hierarchy["subclasses"][target].append(class_id)
                edges.add((class_id, target))

            elif get_attribute_parts(base) != ["object"]:
                hierarchy["external_base"].add(class_id)

    # -----------------------------------------------------
    # Module-level registries, e.g. HANDLERS = {"a": handle_a}.
    # Whoever reads the registry may run any member.
    # -----------------------------------------------------

    registries = {}

    for data in parsed_files.values():

        scope = module_scope(data["module"])

        for node in data["tree"].body:

            if not (
                isinstance(node, (ast.Assign, ast.AnnAssign))
                and node.value is not None
                and not isinstance(node.value, ast.Name)
            ):
                continue

            members = {
                resolve_symbol(get_attribute_parts(child), scope, hierarchy)
                for child in ast.walk(node.value)
                if isinstance(child, (ast.Name, ast.Attribute))
            } - {None}

            targets = (
                node.targets if isinstance(node, ast.Assign) else [node.target]
            )

            for target in targets:
                if members and isinstance(target, ast.Name):
                    registries[f"{data['module']}::{target.id}"] = members

    def registry_members(parts, scope):
        """Members of the module-level registry a name refers to."""

        if not parts or parts[0] in scope["local_names"]:
            return set()

        root = parts[0]

        if root in scope["imported_symbols"]:
            module, name = scope["imported_symbols"][root]
        elif root in scope["module_aliases"] and len(parts) > 1:
            module, name = scope["module_aliases"][root], parts[1]
        else:
            module, name = scope["module"], root

        return registries.get(f"{module}::{name}", set())

    # -----------------------------------------------------
    # Constructs that cannot be resolved: report, never ignore.
    # -----------------------------------------------------

    def report_unsupported(file_path, module, line, text, reason):
        unresolved_calls.append({
            "kind": "unsupported_construct",
            "caller": f"{module}::<module>",
            "file": file_path.relative_to(project_root).as_posix(),
            "line": line,
            "call": text,
            "candidate_target": None,
            "category": "unsupported_construct",
            "reason": reason,
        })

    for file_path, data in parsed_files.items():
        for line, text, reason in find_unsupported_constructs(data["tree"]):
            report_unsupported(file_path, data["module"], line, text, reason)

    for function in function_index.values():

        scope = module_scope(function["module"])

        for decorator in function["node"].decorator_list:
            call = decorator if isinstance(decorator, ast.Call) else None
            parts = get_attribute_parts(call.func if call else decorator)
            target = resolve_symbol(parts, scope, hierarchy)
            registering = parts[-1:] == ["register"] or (
                target in function_index
                and stores_its_argument(function_index[target]["node"])
            )

            if registering:
                report_unsupported(
                    Path(function["file"]), function["module"],
                    decorator.lineno, ".".join(parts), "decorator_registry",
                )

    # -----------------------------------------------------
    # Third pass: resolve calls and references.
    # -----------------------------------------------------

    for caller in function_index.values():

        scope = module_scope(caller["module"])
        qualified = caller["qualified_name"].split(".")

        scope["function_scope"] = caller["function_scope"] + [caller["name"]]
        scope["scope_prefix"] = qualified

        # Imports made inside this function.
        if caller["local_imports"]:
            symbols, aliases, external, external_aliases = extract_imports(
                ast.Module(body=caller["local_imports"], type_ignores=[]),
                caller["module"],
                available_modules,
                Path(caller["file"]).name == "__init__.py",
                packages,
            )
            scope["imported_symbols"].update(symbols)
            scope["module_aliases"].update(aliases)
            scope["external_symbols"].update(external)
            scope["external_module_aliases"].update(external_aliases)

        assigned = defaultdict(set)

        for name, value in caller["assignments"]:
            target = None

            if isinstance(value, ast.Call):
                target = resolve_symbol(
                    get_attribute_parts(value.func), scope, hierarchy
                )

            assigned[name].add(target if target in class_index else None)

        scope["local_names"] = set(caller["parameters"]) | set(assigned)
        scope["instance_types"] = {
            name: next(iter(types))
            for name, types in assigned.items()
            if len(types) == 1 and None not in types
        }

        def record(category, reason, call_node, candidate):
            unresolved_calls.append({
                "kind": "unresolved_call",
                "caller": caller["function_id"],
                "file": Path(caller["file"])
                .relative_to(project_root)
                .as_posix(),
                "line": call_node.lineno,
                "call": ast.unparse(call_node.func),
                "candidate_target": candidate,
                "category": category,
                "reason": reason,
            })

        for call_node in caller["calls"]:

            parts = get_attribute_parts(call_node.func)
            edges.update(
                (caller["function_id"], member)
                for member in registry_members(parts, scope)
                if member != caller["function_id"]
            )

            dynamic = resolve_getattr(call_node, caller, hierarchy)

            if dynamic is not None:

                if dynamic:
                    edges.update(
                        (caller["function_id"], item) for item in dynamic
                    )
                else:
                    record(
                        "dynamic_dispatch", "getattr", call_node, None
                    )

                continue

            if is_builtin_attribute_call(call_node) or (
                is_builtin_call(call_node)
                and call_node.func.id not in scope["imported_symbols"]
                and resolve_symbol(
                    [call_node.func.id], scope, hierarchy
                ) is None
            ):

                ignored_builtin_calls += 1
                continue

            targets, candidate, category, reason = resolve_call(
                call_node,
                caller,
                scope,
                hierarchy,
            )

            if targets:
                edges.update(
                    (caller["function_id"], item) for item in targets
                )
                continue

            if category == "external":
                ignored_external_calls += 1

                # Keep the candidate so deleted-function detection works.
                if candidate is None:
                    continue

            record(category, reason, call_node, candidate)

        # Functions and classes used as values (callbacks, registries).
        for node in caller["references"]:
            parts = get_attribute_parts(node)
            target = resolve_symbol(parts, scope, hierarchy)

            if target and target != caller["function_id"]:
                edges.add((caller["function_id"], target))

            edges.update(
                (caller["function_id"], member)
                for member in registry_members(parts, scope)
                if member != caller["function_id"]
            )

    edges.update(fixture_edges(function_index))

    return (
        function_index,
        edges,
        unresolved_calls,
        ignored_builtin_calls,
        ignored_external_calls,
        {
            "python_files_discovered": len(python_files),
            "python_files_parsed": len(parsed_files),
            "skipped_files": skipped_files,
        },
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
    seen = set()

    for result in report.get("results", []):

        file_path = Path(result["file"])

        if not file_path.is_absolute():
            file_path = project_root / file_path

        file_path = file_path.resolve()

        try:

            module_name = get_module_name(
                file_path,
                project_root,
            )

        except ValueError:
            continue

        symbols = result.get("symbols", {})
        old_module = module_name

        if result.get("old_path"):
            old_module = get_module_name(
                (project_root / result["old_path"]).resolve(),
                project_root,
            )

        # A moved module breaks every importer of its unchanged symbols.
        moved = [
            (old_module, symbol)
            for symbol in symbols.get("unchanged", [])
            if old_module != module_name
        ]

        for symbol_module, symbol in moved:
            function_id = f"{symbol_module}::{symbol['qualified_name']}"
            new_id = f"{module_name}::{symbol['qualified_name']}"

            for item_id in (function_id, new_id):

                if (item_id, "moved") in seen:
                    continue

                seen.add((item_id, "moved"))
                changed_functions.append({
                    "function_id": item_id,
                    "name": symbol.get("name"),
                    "file": file_path.relative_to(project_root).as_posix(),
                    "line_start": symbol.get("line_start"),
                    "line_end": symbol.get("line_end"),
                    "type": symbol.get("type"),
                    "change_type": "moved",
                })

        for category in ["added", "modified", "deleted"]:

            for symbol in symbols.get(category, []):

                if category == "deleted":

                    qualified_name = (
                        symbol.get("base_qualified_name")
                        or symbol.get("qualified_name")
                        or symbol.get("name")
                    )

                else:

                    qualified_name = (
                        symbol.get("head_qualified_name")
                        or symbol.get("qualified_name")
                        or symbol.get("name")
                    )

                if not qualified_name:
                    continue

                function_id = (
                    f"{old_module if category == 'deleted' else module_name}"
                    f"::{qualified_name}"
                )

                key = (function_id, category)

                if key not in seen:

                    seen.add(key)

                    changed_functions.append({
                        "function_id": function_id,
                        "name": symbol.get(
                            "name",
                            qualified_name.split(".")[-1],
                        ),
                        "file": file_path.relative_to(project_root).as_posix(),
                        "line_start": symbol.get(
                            "line_start", symbol.get("head_line_start")
                        ),
                        "line_end": symbol.get(
                            "line_end", symbol.get("head_line_end")
                        ),
                        "type": symbol.get("type", symbol.get("head_type")),
                        "change_type": category,
                    })

                # Handle modified symbols whose identity changed.
                if (
                    category == "modified"
                    and symbol.get("base_qualified_name")
                    and symbol.get("head_qualified_name")
                    and symbol["base_qualified_name"]
                    != symbol["head_qualified_name"]
                ):

                    base_id = (
                        f"{module_name}::"
                        f"{symbol['base_qualified_name']}"
                    )

                    base_key = (base_id, "modified")

                    if base_key not in seen:

                        seen.add(base_key)

                        changed_functions.append({
                            "function_id": base_id,
                            "name": symbol.get("name"),
                            "file": file_path.relative_to(project_root).as_posix(),
                            "line_start": symbol.get("base_line_start"),
                            "line_end": symbol.get("base_line_end"),
                            "type": symbol.get("base_type"),
                            "change_type": "modified",
                        })

    return changed_functions


# =========================================================
# 8. FIND DIRECT AND TRANSITIVE IMPACTS USING BFS
# =========================================================

def find_affected_functions(
    changed_functions,
    reverse_graph,
    function_index,
):

    queue = deque()

    visited = set()
    distances = {}

    for item in changed_functions:

        function_id = item["function_id"]

        if function_id in visited:
            continue

        queue.append((function_id, 0))
        visited.add(function_id)

    while queue:

        current, distance = queue.popleft()

        callers = reverse_graph.get(
            current,
            set(),
        )

        for caller in sorted(callers):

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
            "distance": distance,
            "impact_source": "dependency_graph",
        })

    affected.sort(
        key=lambda item: (
            item["distance"],
            item["file"],
            item["line_start"],
        )
    )

    return affected


# =========================================================
# 9. HANDLE DELETED FUNCTION REFERENCES
# =========================================================

def find_deleted_function_callers(
    changed_functions,
    unresolved_calls,
    function_index,
):

    deleted_ids = {
        item["function_id"]
        for item in changed_functions
        if item["change_type"] in {"deleted", "moved"}
    }

    affected = []
    seen = set()

    for unresolved in unresolved_calls:

        candidate = unresolved.get("candidate_target")

        if candidate not in deleted_ids:
            continue

        caller_id = unresolved.get("caller")

        if not caller_id or caller_id in seen:
            continue

        caller = function_index.get(caller_id)

        if not caller:
            continue

        seen.add(caller_id)

        affected.append({
            "function_id": caller_id,
            "name": caller["name"],
            "file": caller["file"],
            "line_start": caller["line_start"],
            "line_end": caller["line_end"],
            "distance": 1,
            "impact_source": "reference_to_deleted_function",
            "deleted_target": candidate,
        })

    return affected


# =========================================================
# 10. MAIN PHASE 3 PIPELINE
# =========================================================

def run_phase3(project_root, report_path, output_path):

    project_root = Path(project_root).resolve()
    report_path = Path(report_path).resolve()
    output_path = Path(output_path).resolve()

    if not project_root.is_dir():
        raise NotADirectoryError(
            f"Project root not found: {project_root}"
        )

    if not report_path.is_file():
        raise FileNotFoundError(
            f"Phase 2 report not found: {report_path}"
        )

    with report_path.open(
        "r",
        encoding="utf-8-sig",
    ) as file:

        phase2_report = json.load(file)

    started = time.perf_counter()

    # Step 1: Read changed symbols.
    changed_functions = extract_changed_functions(
        phase2_report,
        project_root,
    )

    # Step 2: Analyze repository.
    (
        function_index,
        edges,
        unresolved_calls,
        ignored_builtin_calls,
        ignored_external_calls,
        coverage,
    ) = analyze_repository(
        project_root,
        {
            get_module_name(
                (project_root / path).resolve(), project_root
            )
            for result in phase2_report.get("results", [])
            for path in [
                result.get("old_path")
                or (result["file"] if result.get("status") == "deleted" else "")
            ]
            if path.endswith(".py")
        },
    )

    # Step 3: Build reverse graph.
    reverse_graph = build_reverse_graph(edges)

    # Step 4: Find affected functions.
    affected_functions = find_affected_functions(
        changed_functions,
        reverse_graph,
        function_index,
    )

    # Step 5: Handle deleted functions.
    deleted_callers = find_deleted_function_callers(
        changed_functions,
        unresolved_calls,
        function_index,
    )

    existing_affected_ids = {
        item["function_id"]
        for item in affected_functions
    }

    for item in deleted_callers:

        if item["function_id"] not in existing_affected_ids:

            affected_functions.append(item)

            existing_affected_ids.add(
                item["function_id"]
            )

    affected_functions.sort(
        key=lambda item: (
            item["distance"],
            item["file"],
            item["line_start"],
        )
    )

    # External candidates were only needed for deleted-function detection.
    unresolved_calls = [
        item for item in unresolved_calls if item["category"] != "external"
    ]

    # Reports must not contain machine-specific absolute paths.
    for item in affected_functions:
        item["file"] = Path(item["file"]).relative_to(project_root).as_posix()

    categories = defaultdict(int, builtin=ignored_builtin_calls)

    for item in unresolved_calls:
        categories[item["category"]] += 1

    categories["external"] = ignored_external_calls

    module_level_changes = [
        result["file"]
        for result in phase2_report.get("results", [])
        if result.get("module_level_changed")
        and not result["file"].startswith("tests/")
    ]

    # The graph only knows Python. A configuration or resource change may
    # affect any test.
    untracked_changes = [
        result["file"]
        for result in phase2_report.get("results", [])
        if result.get("skipped")
        and not result["file"].startswith(("tests/", "docs/"))
        and not result["file"].endswith((".md", ".rst"))
    ]

    partial_reasons = []

    if untracked_changes:
        partial_reasons.append(
            "non-Python files changed: " + ", ".join(untracked_changes)
        )

    for category in sorted(BLOCKING_CATEGORIES):
        if categories[category]:
            partial_reasons.append(
                f"{categories[category]} calls in category '{category}'"
            )

    unparsed = [
        item for item in coverage["skipped_files"]
        if item["affects_completeness"]
    ]

    if unparsed:
        partial_reasons.append(f"{len(unparsed)} source files not parsed")

    if any(result.get("errors") for result in phase2_report.get("results", [])):
        partial_reasons.append("symbol extraction errors in Phase 2")

    if module_level_changes:
        partial_reasons.append(
            "module-level code changed in: "
            + ", ".join(module_level_changes)
        )

    # Step 6: Build report.
    output = {
        "base_commit": phase2_report.get("base_commit"),
        "head_commit": phase2_report.get("head_commit"),

        "base_sha": phase2_report.get("base_sha"),
        "head_sha": phase2_report.get("head_sha"),

        "changed_functions": changed_functions,
        "direct_callers": {
            item["function_id"]: sorted(
                reverse_graph.get(item["function_id"], [])
            )
            for item in changed_functions
        },
        "affected_functions": affected_functions,

        "dependency_edges_count": len(edges),
        "functions_analyzed": len(function_index),

        "unresolved_calls": unresolved_calls,
        "unresolved_calls_count": len(unresolved_calls),

        "ignored_builtin_calls_count": ignored_builtin_calls,
        "ignored_external_calls_count": ignored_external_calls,

        **coverage,
        "unresolved_by_category": dict(sorted(categories.items())),
        "module_level_changes": module_level_changes,
        "untracked_changes": untracked_changes,
        "unresolved_by_reason": dict(sorted(Counter(
            f"{item['category']}:{item['reason']}" for item in unresolved_calls
        ).items())),
        "partial_reasons": partial_reasons,
        "analysis_seconds": round(time.perf_counter() - started, 3),

        "deleted_function_callers_count": len(deleted_callers),

        "analysis_status": (
            "partial"
            if partial_reasons
            else "complete"
        ),
    }

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("\n========== DEPENDENCY ANALYSIS ==========")

    print(f"Functions analyzed: {len(function_index)}")
    print(f"Dependency edges: {len(edges)}")
    print(f"Changed functions: {len(changed_functions)}")
    print(f"Affected functions: {len(affected_functions)}")
    print(f"Deleted function callers: {len(deleted_callers)}")

    print(f"Ignored built-in calls: {ignored_builtin_calls}")
    print(f"Ignored external calls: {ignored_external_calls}")

    print(f"Unresolved calls: {len(unresolved_calls)}")
    print(f"Analysis status: {output['analysis_status']}")
    print(f"Unresolved by category: {output['unresolved_by_category']}")

    print(f"Report saved to: {output_path}")

    return output
