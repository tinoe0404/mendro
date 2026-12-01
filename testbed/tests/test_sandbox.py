"""Tests for testbed sandbox guard."""

import os
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from testbed.sandbox import (
    SandboxError,
    SandboxGuard,
    SandboxNotMounted,
    SandboxViolation,
    guard_from_settings,
)
from testbed.settings import TestbedSettings


def test_sandbox_exceptions_hierarchy() -> None:
    assert issubclass(SandboxNotMounted, SandboxError)
    assert issubclass(SandboxViolation, SandboxError)
    assert issubclass(SandboxError, Exception)


def test_resolve_accepts_root_itself(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    guard = SandboxGuard(root)
    assert guard.resolve(root) == root.resolve()


def test_resolve_accepts_file_inside_root(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    target_file = root / "app" / "tmp" / "export.csv"
    target_file.parent.mkdir(parents=True)
    target_file.touch()

    guard = SandboxGuard(root)
    assert guard.resolve(target_file) == target_file.resolve()


def test_resolve_refuses_absolute_path_outside(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.touch()

    guard = SandboxGuard(root)
    with pytest.raises(SandboxViolation):
        guard.resolve(outside)


def test_resolve_refuses_dot_dot_escape(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    guard = SandboxGuard(root)

    with pytest.raises(SandboxViolation):
        guard.resolve(root / ".." / "escape.txt")

    with pytest.raises(SandboxViolation):
        guard.resolve(root / "app" / ".." / ".." / "escape.txt")


def test_resolve_refuses_symlink_pointing_outside(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    outside_file = outside_dir / "secret.txt"
    outside_file.touch()

    symlink_inside = root / "symlink_out"
    os.symlink(outside_dir, symlink_inside)

    guard = SandboxGuard(root)
    with pytest.raises(SandboxViolation):
        guard.resolve(symlink_inside)

    with pytest.raises(SandboxViolation):
        guard.resolve(symlink_inside / "secret.txt")


def test_resolve_refuses_symlink_chain_pointing_outside(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    target_outside = tmp_path / "target_outside"
    target_outside.mkdir()

    hop2 = tmp_path / "hop2"
    os.symlink(target_outside, hop2)

    hop1 = root / "hop1"
    os.symlink(hop2, hop1)

    guard = SandboxGuard(root)
    with pytest.raises(SandboxViolation):
        guard.resolve(hop1)


def test_resolve_refuses_sibling_folder_starting_with_root_name(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    sibling = tmp_path / "sandbox2"
    sibling.mkdir()
    sibling_file = sibling / "data.txt"
    sibling_file.touch()

    guard = SandboxGuard(root)
    with pytest.raises(SandboxViolation):
        guard.resolve(sibling)

    with pytest.raises(SandboxViolation):
        guard.resolve(sibling_file)


@given(
    parts=st.lists(
        st.sampled_from(
            ["..", ".", "app", "logs", "tmp", "file.txt", "sandbox2", "sub"]
        ),
        min_size=1,
        max_size=10,
    )
)
def test_resolve_hypothesis_property(
    tmp_path_factory: pytest.TempPathFactory, parts: list[str]
) -> None:
    root = tmp_path_factory.mktemp("hyp_root")
    guard = SandboxGuard(root)
    test_path = root.joinpath(*parts)

    try:
        resolved = guard.resolve(test_path)
    except SandboxViolation:
        pass
    else:
        assert resolved.is_relative_to(root.resolve())


def test_require_mounted_raises_when_is_mount_false(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    guard = SandboxGuard(root, is_mount=lambda _p: False)
    with pytest.raises(
        SandboxNotMounted, match="Refusing to run: .* is not a mount point"
    ):
        guard.require_mounted()


def test_require_mounted_passes_when_is_mount_true_and_exists(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    guard = SandboxGuard(root, is_mount=lambda _p: True)
    guard.require_mounted()


def test_require_mounted_raises_when_root_missing(tmp_path: Path) -> None:
    missing_root = tmp_path / "does_not_exist"
    guard = SandboxGuard(missing_root, is_mount=lambda _p: True)
    with pytest.raises(SandboxNotMounted):
        guard.require_mounted()


def test_default_guard_refuses_on_mac_when_sandbox_not_mounted() -> None:
    default_root = Path("/sandbox")
    if default_root.exists() and os.path.ismount(default_root):
        pytest.skip("/sandbox exists and is an active mount point (running inside VM)")

    guard = guard_from_settings()
    with pytest.raises(
        SandboxNotMounted, match="Refusing to run: /sandbox is not a mount point"
    ):
        guard.require_mounted()


def test_guard_from_settings_uses_configured_root(tmp_path: Path) -> None:
    custom_root = tmp_path / "custom"
    settings = TestbedSettings(sandbox_root=custom_root)
    guard = guard_from_settings(settings)
    assert guard.root == custom_root
