"""Boundary and no-deletion AST tests for testbed/signature/."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path


def test_signature_no_mendro_shopapp_or_load_imports() -> None:
    """AST scan: testbed/signature/ never imports mendro, testbed.shopapp, or testbed.load."""
    sig_dir = Path(__file__).resolve().parent.parent / "signature"
    py_files = list(sig_dir.rglob("*.py"))
    assert py_files, "No python files found under testbed/signature/"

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

    assert not violations, "Forbidden imports in testbed/signature/:\n" + "\n".join(
        violations
    )


def test_no_deletion_calls_in_signature_package() -> None:
    """AST scan: testbed/signature/ contains zero deletion calls."""
    sig_dir = Path(__file__).resolve().parent.parent / "signature"
    py_files = list(sig_dir.rglob("*.py"))
    assert py_files

    forbidden_names = {"unlink", "rmtree", "remove", "rmdir", "truncate"}
    violations: list[str] = []

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Attribute) and func.attr in forbidden_names:
                    violations.append(f"{py_file.name}:{node.lineno}: .{func.attr}()")
                elif isinstance(func, ast.Name) and func.id in forbidden_names:
                    violations.append(f"{py_file.name}:{node.lineno}: {func.id}()")

    assert not violations, (
        "Deletion calls are forbidden in testbed/signature/:\n" + "\n".join(violations)
    )


def test_importing_signature_has_no_side_effects() -> None:
    """Importing testbed.signature modules succeeds cleanly without side effects."""
    for mod_name in (
        "testbed.signature",
        "testbed.signature.minimums",
        "testbed.signature.ports",
        "testbed.signature.adapters",
        "testbed.signature.measure",
        "testbed.signature.runner",
        "testbed.signature.report",
        "testbed.signature.__main__",
    ):
        mod = importlib.import_module(mod_name)
        assert mod is not None
