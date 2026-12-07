#!/usr/bin/env python3

"""Tests of the repository's documentation conventions.

Author: Rajib Dash

Every Python file must name its author, and every module, class and function
of the package must be described by a docstring.
"""
import ast
from pathlib import Path

import pytest

__author__ = "Rajib Dash"

ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = sorted((ROOT / "src" / "ambient_iot").glob("*.py"))
TEST_FILES = sorted((ROOT / "tests").glob("*.py"))


def _relative(path: Path) -> str:
    """Return ``path`` relative to the repository root, for readable test names."""
    return str(path.relative_to(ROOT))


def _definitions(tree: ast.AST):
    """Yield every function and class definition in a module, including nested ones."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node


def test_expected_files_are_present():
    """The package and the test suite are found where the layout puts them."""
    assert {p.stem for p in SOURCE_FILES} >= {"cli", "coding", "devices", "energy", "link_budget", "mac", "phy",
                                               "r2d", "workflow"}
    assert len(TEST_FILES) >= 9


@pytest.mark.parametrize("path", SOURCE_FILES + TEST_FILES, ids=_relative)
def test_python_file_names_its_author(path):
    """The module docstring carries the author line and ``__author__`` is set."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert "Author: Rajib Dash" in (ast.get_docstring(tree) or "")
    authors = [node.value.value for node in tree.body
               if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "__author__"]
    assert authors == ["Rajib Dash"]


@pytest.mark.parametrize("path", SOURCE_FILES + TEST_FILES, ids=_relative)
def test_every_function_and_class_is_documented(path):
    """No function or class, public or private, is left without a description."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    missing = [f"{node.name} (line {node.lineno})" for node in _definitions(tree)
               if not (ast.get_docstring(node) or "").strip()]
    assert missing == []


@pytest.mark.parametrize("path", SOURCE_FILES, ids=_relative)
def test_public_functions_document_their_parameters_and_result(path):
    """Public functions that take arguments or return a value say so in their docstring."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    problems = []
    for node in _definitions(tree):
        if isinstance(node, ast.ClassDef) or node.name.startswith("_"):
            continue
        doc = ast.get_docstring(node) or ""
        # ``self`` and ``cls`` are implied; properties read like attributes and need no sections.
        arguments = [a.arg for a in node.args.args + node.args.kwonlyargs if a.arg not in ("self", "cls")]
        is_property = any(getattr(d, "id", "") == "property" for d in node.decorator_list)
        returns_value = any(isinstance(n, ast.Return) and n.value is not None for n in ast.walk(node))
        if arguments and not is_property and "Parameters" not in doc:
            problems.append(f"{node.name}: no Parameters section")
        if returns_value and not is_property and "Returns" not in doc:
            problems.append(f"{node.name}: no Returns section")
    assert problems == []
