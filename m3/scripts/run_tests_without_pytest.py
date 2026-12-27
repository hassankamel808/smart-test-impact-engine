"""
Stand-in runner for machines without pytest. NOT a replacement for pytest.

Supports only what tests/ uses: tmp_path, mark.parametrize and raises.
    python scripts/run_tests_without_pytest.py
"""
import contextlib
import importlib
import inspect
import itertools
import sys
import tempfile
import traceback
import types
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@contextlib.contextmanager
def raises(expected):
    try:
        yield
    except expected:
        return
    raise AssertionError(f"did not raise {expected}")


def parametrize(names, values):
    def decorate(function):
        keys = [n.strip() for n in names.split(",")]
        cases = [
            dict(zip(keys, value if len(keys) > 1 else [value]))
            for value in values
        ]
        function.__dict__.setdefault("params", []).append(cases)
        return function
    return decorate


shim = types.ModuleType("pytest")
shim.raises = raises
shim.mark = types.SimpleNamespace(parametrize=parametrize)
sys.modules["pytest"] = shim


def main():
    passed, failed = 0, []

    for path in sorted((ROOT / "tests").glob("test_*.py")):
        module = importlib.import_module(f"tests.{path.stem}")

        for name, function in list(vars(module).items()):
            if not (name.startswith("test_") and inspect.isfunction(function)):
                continue

            for combo in itertools.product(*getattr(function, "params", [])):
                kwargs = {k: v for case in combo for k, v in case.items()}

                with tempfile.TemporaryDirectory() as directory:
                    if "tmp_path" in inspect.signature(function).parameters:
                        kwargs["tmp_path"] = Path(directory)

                    stdout = sys.stdout
                    try:
                        with open(Path(directory) / ".log", "w") as log:
                            sys.stdout = log
                            function(**kwargs)
                        passed += 1
                    except Exception:
                        failed.append((path.name, name, traceback.format_exc()))
                    finally:
                        sys.stdout = stdout

    for file, name, error in failed:
        print(f"FAILED {file}::{name}\n{error}")

    print(f"{passed} passed, {len(failed)} failed (stand-in runner, not pytest)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
