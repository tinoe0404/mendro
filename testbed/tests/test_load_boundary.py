"""Boundary tests: testbed/load imports nothing from testbed.shopapp or mendro."""

from __future__ import annotations

import ast
from pathlib import Path


def test_load_imports_no_shopapp_or_mendro() -> None:
    """AST scan: testbed/load/ never imports from testbed.shopapp or mendro."""
    load_dir = Path(__file__).resolve().parent.parent / "load"
    py_files = list(load_dir.rglob("*.py"))
    assert py_files, "No python files found under testbed/load/"

    allowed_testbed_imports = {
        "testbed",
        "testbed.load",
        "testbed.loopback",
        "testbed.sandbox",
        "testbed.settings",
    }

    violations: list[str] = []
    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        tree = ast.parse(content, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    mod = alias.name
                    if mod == "mendro" or mod.startswith("mendro."):
                        violations.append(f"{py_file.name}:{node.lineno}: import {mod}")
                    if mod.startswith("testbed.shopapp"):
                        violations.append(f"{py_file.name}:{node.lineno}: import {mod}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                mod = node.module
                if mod == "mendro" or mod.startswith("mendro."):
                    violations.append(
                        f"{py_file.name}:{node.lineno}: from {mod} import ..."
                    )
                if mod.startswith("testbed.shopapp"):
                    violations.append(
                        f"{py_file.name}:{node.lineno}: from {mod} import ..."
                    )
                # testbed.load can import testbed.sandbox and testbed.settings
                if (
                    mod.startswith("testbed.")
                    and mod not in allowed_testbed_imports
                    and not mod.startswith("testbed.load")
                ):
                    violations.append(
                        f"{py_file.name}:{node.lineno}: from {mod} import ..."
                    )

    assert not violations, (
        "testbed/load/ must not import testbed.shopapp or mendro:\n"
        + "\n".join(violations)
    )
