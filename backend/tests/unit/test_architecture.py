"""Architecture tests: enforce the Clean Architecture dependency rule.

  presentation  ->  application  ->  domain
Inner layers must never import outer layers or frameworks.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src" / "cw_tool"
FRAMEWORKS = ("fastapi", "pydantic", "starlette", "uvicorn", "httpx")


def imported_modules(layer: str) -> set[str]:
    modules: set[str] = set()
    for file in (SRC / layer).rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module)
    return modules


@pytest.mark.parametrize(
    ("layer", "forbidden"),
    [
        (
            "domain",
            (
                "cw_tool.application",
                "cw_tool.infrastructure",
                "cw_tool.presentation",
                *FRAMEWORKS,
            ),
        ),
        ("application", ("cw_tool.infrastructure", "cw_tool.presentation", *FRAMEWORKS)),
        ("infrastructure", ("cw_tool.presentation", "fastapi")),
    ],
)
def test_layer_does_not_depend_on_outer_layers(layer: str, forbidden: tuple[str, ...]) -> None:
    offending = {m for m in imported_modules(layer) if m.startswith(forbidden)}
    assert offending == set(), f"{layer} must not import {offending}"


def test_layers_exist() -> None:
    assert imported_modules("domain")
    assert imported_modules("application")
    assert imported_modules("infrastructure")
