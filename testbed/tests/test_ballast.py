"""Tests for the sandbox ballast generator."""

from __future__ import annotations

from pathlib import Path

import pytest

from testbed.sandbox import SandboxGuard, SandboxNotMounted, SandboxViolation
from testbed.scripts.ballast import (
    BALLAST_FILENAME,
    compute_ballast_bytes,
    ensure_ballast,
    main,
)
from testbed.settings import TestbedSettings


def test_compute_ballast_bytes_from_total_and_used() -> None:
    """Computes exact byte size needed to reach target percentage."""
    # 10,000 total, 1,000 used (10%), target 50% -> 5,000 target used -> 4,000 needed
    assert compute_ballast_bytes(10_000, 1_000, 50.0, existing_ballast_bytes=0) == 4_000


def test_compute_ballast_bytes_accounts_for_existing_file() -> None:
    """Accounts for existing ballast file size when computing target size."""
    # 10,000 total, 5,000 used (including 4,000 existing ballast), target 50% -> 4,000
    assert (
        compute_ballast_bytes(10_000, 5_000, 50.0, existing_ballast_bytes=4_000)
        == 4_000
    )


@pytest.mark.parametrize("bad_target", [9.9, 0.0, -5.0, 80.1, 100.0, float("nan")])
def test_ballast_refuses_target_outside_bounds(
    tmp_path: Path, bad_target: float
) -> None:
    """Refuses target percentages outside [10, 80]."""
    root = tmp_path / "sandbox"
    (root / "ballast").mkdir(parents=True)
    settings = TestbedSettings(sandbox_root=root)
    guard = SandboxGuard(root, is_mount=lambda _p: True)

    with pytest.raises(ValueError, match="target_pct"):
        ensure_ballast(
            settings=settings,
            guard=guard,
            target_pct=bad_target,
            disk_usage=lambda _p: (10_000, 1_000),
        )


def test_ballast_refuses_path_outside_sandbox(tmp_path: Path) -> None:
    """Refuses if ballast_dir resolves outside sandbox root."""
    root = tmp_path / "sandbox"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "ballast").symlink_to(outside)

    settings = TestbedSettings(sandbox_root=root)
    guard = SandboxGuard(root, is_mount=lambda _p: True)

    with pytest.raises(SandboxViolation):
        ensure_ballast(
            settings=settings,
            guard=guard,
            target_pct=50.0,
            disk_usage=lambda _p: (10_000, 1_000),
        )


def test_ballast_creates_file_and_is_idempotent(tmp_path: Path) -> None:
    """Creates ballast file on first run and does not rewrite when already at target."""
    root = tmp_path / "sandbox"
    (root / "ballast").mkdir(parents=True)
    settings = TestbedSettings(sandbox_root=root)
    guard = SandboxGuard(root, is_mount=lambda _p: True)

    # First run: 10,000 total, 1,000 used -> writes 4,000 bytes
    res1 = ensure_ballast(
        settings=settings,
        guard=guard,
        target_pct=50.0,
        disk_usage=lambda _p: (10_000, 1_000),
    )
    ballast_file = root / "ballast" / BALLAST_FILENAME
    assert res1.changed is True
    assert res1.size_bytes == 4_000
    assert ballast_file.stat().st_size == 4_000

    # Second run: 10,000 total, 5,000 used (includes 4,000 ballast) -> no write
    mtime_before = ballast_file.stat().st_mtime_ns
    res2 = ensure_ballast(
        settings=settings,
        guard=guard,
        target_pct=50.0,
        disk_usage=lambda _p: (10_000, 5_000),
    )
    assert res2.changed is False
    assert res2.size_bytes == 4_000
    assert ballast_file.stat().st_mtime_ns == mtime_before


def test_ballast_never_writes_when_disk_already_meets_target(tmp_path: Path) -> None:
    """Never writes if current disk usage already meets or exceeds target."""
    root = tmp_path / "sandbox"
    (root / "ballast").mkdir(parents=True)
    settings = TestbedSettings(sandbox_root=root)
    guard = SandboxGuard(root, is_mount=lambda _p: True)

    res = ensure_ballast(
        settings=settings,
        guard=guard,
        target_pct=50.0,
        disk_usage=lambda _p: (10_000, 6_000),
    )
    ballast_file = root / "ballast" / BALLAST_FILENAME
    assert res.changed is False
    assert not ballast_file.exists()


def test_ballast_cli_refuses_when_not_mounted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI refuses via SandboxNotMounted when sandbox is not a mount point."""
    root = tmp_path / "sandbox"
    (root / "ballast").mkdir(parents=True)
    monkeypatch.setenv("TESTBED_SANDBOX_ROOT", str(root))

    with pytest.raises(SandboxNotMounted):
        main([])
