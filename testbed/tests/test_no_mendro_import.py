"""Tests that the testbed package never imports mendro."""

import ast
from pathlib import Path


def test_testbed_never_imports_mendro() -> None:
    repo_root = Path(__file__).resolve().parent.parent.parent
    testbed_dir = repo_root / "testbed"
    py_files = list(testbed_dir.rglob("*.py"))
    assert py_files, "No python files found under testbed/"

    violations: list[str] = []
    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        tree = ast.parse(content, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "mendro" or alias.name.startswith("mendro."):
                        violations.append(
                            f"{py_file.relative_to(repo_root)}:{node.lineno}: import {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom) and (
                node.module == "mendro"
                or (node.module and node.module.startswith("mendro."))
            ):
                violations.append(
                    f"{py_file.relative_to(repo_root)}:{node.lineno}: from {node.module} import ..."
                )

    assert not violations, "Testbed files must not import mendro:\n" + "\n".join(
        violations
    )
