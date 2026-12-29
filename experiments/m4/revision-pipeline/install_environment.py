"""Install a project and its test dependencies. Runs inside Dockerfile.environment, in /app.

Test dependencies come from the project's own declarations: extras and dependency groups called
test, tests or testing, and the usual test requirements files. Only when there are none are the
"dev" ones used. pytest is added if the project did not install it; Coverage.py is pinned to the
version used for Black. What was used is written to /opt/m4-environment.json.
"""

import importlib.metadata as metadata
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

COVERAGE = "coverage==7.17.3"
TEST, DEV = ("test", "tests", "testing"), ("dev",)


def normal(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def pip(*args):
    subprocess.run([sys.executable, "-m", "pip", "install", "--use-pep517", *args], check=True)


def project_extras():
    """Extras the installed project really offers, whichever build system declares them."""
    for distribution in metadata.distributions():
        origin = distribution.read_text("direct_url.json")
        if origin and json.loads(origin)["url"].rstrip("/") == "file:///app":
            return distribution.metadata.get_all("Provides-Extra") or []
    raise SystemExit("The project was not installed from /app")


def group_requirements(groups, name, seen=()):
    if name in seen:
        raise SystemExit(f"Dependency group {name} includes itself")
    found = []
    for item in groups[name]:
        found += [item] if isinstance(item, str) else group_requirements(
            groups, normal(item["include-group"]), (*seen, name))
    return found


def requirement_files(names):
    found = []
    for name in names:
        found += [p for p in (f"requirements/{name}.txt", f"requirements-{name}.txt", f"requirements_{name}.txt",
                              f"{name}-requirements.txt", f"{name}_requirements.txt") if Path(p).is_file()]
    if names == TEST and Path("tests/requirements.txt").is_file():
        found.append("tests/requirements.txt")
    return found


def main():
    pyproject = tomllib.loads(Path("pyproject.toml").read_text("utf-8")) if Path("pyproject.toml").exists() else {}
    groups = {normal(name): items for name, items in pyproject.get("dependency-groups", {}).items()}
    pip("-e", ".")
    offered = project_extras()
    for names in (TEST, DEV):
        extras = [extra for extra in offered if normal(extra) in names]
        used_groups = [name for name in groups if name in names]
        files = requirement_files(names)
        if extras or used_groups or files:
            break
    arguments = ["-e", f".[{','.join(extras)}]" if extras else "."]
    for name in used_groups:
        arguments += group_requirements(groups, name)
    for name in files:
        arguments += ["-r", name]
    pip(*arguments)
    pip("pytest", COVERAGE)
    subprocess.run([sys.executable, "-m", "pip", "check"])  # shown in the build log; tests decide
    used = [f"extra:{e}" for e in extras] + [f"group:{g}" for g in used_groups] + files
    Path("/opt/m4-environment.json").write_text(json.dumps(used), encoding="utf-8")
    print("test dependencies from:", used or "nothing declared")


if __name__ == "__main__":
    main()
