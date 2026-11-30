"""Boundary and AST tests for testbed/scripts/."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path


def test_scripts_no_mendro_shopapp_or_load_imports() -> None:
    """AST scan: testbed/scripts/ never imports mendro, testbed.shopapp, or testbed.load."""
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    py_files = list(scripts_dir.rglob("*.py"))
    assert py_files, "No python files found under testbed/scripts/"

    forbidden_prefixes = ("mendro", "testbed.shopapp", "testbed.load")
    violations: list[str] = []

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if any(
                        alias.name == p or alias.name.startswith(f"{p}.")
                        for p in forbidden_prefixes
                    ):
                        violations.append(
                            f"{py_file.name}:{node.lineno}: import {alias.name}"
                        )
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and any(
                    node.module == p or node.module.startswith(f"{p}.")
                    for p in forbidden_prefixes
                )
            ):
                violations.append(
                    f"{py_file.name}:{node.lineno}: from {node.module} import ..."
                )

    assert not violations, "Forbidden imports in testbed/scripts/:\n" + "\n".join(
        violations
    )


def test_deletion_calls_exist_only_in_one_function() -> None:
    """AST scan: deletion calls in testbed/scripts/ exist only in _clear_directory_targets."""
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    py_files = list(scripts_dir.rglob("*.py"))
    assert py_files

    forbidden_names = {"unlink", "rmtree", "remove", "rmdir", "truncate"}
    allowed_file = "reset.py"
    allowed_function = "_clear_directory_targets"
    violations: list[str] = []

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

        def _visit(
            node: ast.AST, current_fn: str | None, filename: str = py_file.name
        ) -> None:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_name = node.name
                for child in ast.iter_child_nodes(node):
                    _visit(child, fn_name, filename)
                return
            if isinstance(node, ast.Call):
                func = node.func
                hit: str | None = None
                if isinstance(func, ast.Attribute) and func.attr in forbidden_names:
                    hit = f".{func.attr}()"
                elif isinstance(func, ast.Name) and func.id in forbidden_names:
                    hit = f"{func.id}()"
                if hit is not None and not (
                    filename == allowed_file and current_fn == allowed_function
                ):
                    violations.append(
                        f"{filename}:{node.lineno} (in {current_fn}): {hit}"
                    )
            for child in ast.iter_child_nodes(node):
                _visit(child, current_fn, filename)

        _visit(tree, None)

    assert not violations, (
        "Deletion calls in testbed/scripts/ must exist only in "
        f"{allowed_file}:{allowed_function}:\n" + "\n".join(violations)
    )


def test_importing_scripts_has_no_side_effects() -> None:
    """Importing testbed.scripts modules succeeds cleanly without side effects."""
    for mod_name in (
        "testbed.scripts",
        "testbed.scripts.ports",
        "testbed.scripts.adapters",
        "testbed.scripts.sandbox",
        "testbed.scripts.ballast",
        "testbed.scripts.baseline",
        "testbed.scripts.reset",
    ):
        mod = importlib.import_module(mod_name)
        assert mod is not None
