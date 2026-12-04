"""Dependency directions, checked from the source.

- ``domain`` imports the standard library and itself.
- ``application`` imports the standard library, ``domain`` and itself.
- ``adapters`` import inward only, and never each other.
- Third-party packages are imported only by adapters.
- Importing saqala, or its mypy plugin, does not load a query engine.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent / "src" / "saqala"
INNER = {"domain": ("saqala.domain",), "application": ("saqala.domain", "saqala.application")}
ENGINE = ("ibis", "pyarrow", "duckdb", "pandas")


def module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def imports(path: Path) -> set[str]:
    """Every module a file imports, anywhere in it, as absolute names."""
    package = module_name(path) if path.name == "__init__.py" else module_name(path).rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package.split(".")[: len(package.split(".")) - node.level + 1] if node.level else []
            target = ".".join([*base, *([node.module] if node.module else [])])
            # `from . import x` names modules; `from .x import y` names a module and its members.
            found.update(f"{target}.{alias.name}" for alias in node.names) if node.module is None else found.add(target)
    return found


def layer(path: Path) -> str:
    relative = path.relative_to(PACKAGE).parts
    return relative[0] if len(relative) > 1 else "root"


def is_within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def is_third_party(module: str) -> bool:
    top = module.partition(".")[0]
    return top != "saqala" and top not in sys.stdlib_module_names


SOURCES = sorted(PACKAGE.rglob("*.py"))


def test_the_layout_is_the_one_these_rules_describe() -> None:
    assert {layer(path) for path in SOURCES} == {"root", "domain", "application", "adapters"}
    assert imports(PACKAGE / "application" / "relation.py") >= {"saqala.domain.schema", "saqala.application.ports"}


@pytest.mark.parametrize("path", SOURCES, ids=module_name)
def test_dependencies_point_inward(path: Path) -> None:
    current, name = layer(path), module_name(path)
    for imported in sorted(imports(path)):
        if is_third_party(imported):
            assert current == "adapters", f"{name} imports {imported}: only adapters may use third-party packages"
        elif current in INNER and is_within(imported, "saqala"):
            allowed = INNER[current]
            assert any(is_within(imported, package) for package in allowed), f"{name} imports {imported}"
        elif current == "adapters" and is_within(imported, "saqala"):
            inward = is_within(imported, "saqala.domain") or is_within(imported, "saqala.application")
            assert inward, f"{name} imports {imported}: adapters depend on the core, not on each other or the wiring"


@pytest.mark.parametrize("module", ["saqala", "saqala.bootstrap", "saqala.adapters.mypy_plugin"])
def test_importing_does_not_load_a_query_engine(module: str) -> None:
    script = f"import sys, {module}; print(*sorted(m for m in {ENGINE!r} if m in sys.modules))"
    completed = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    assert completed.stdout.split() == []


def test_the_engine_is_loaded_by_the_first_relation() -> None:
    script = (
        "import sys, dataclasses, saqala\n"
        "Row = dataclasses.make_dataclass('Row', [('id', int)])\n"
        "saqala.from_objects([Row(1)])\n"
        "print('ibis' in sys.modules)"
    )
    completed = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    assert completed.stdout.strip() == "True"
