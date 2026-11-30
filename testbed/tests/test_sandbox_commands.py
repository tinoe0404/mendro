"""Tests for the sandbox command printer (single source of truth with runbook)."""

from __future__ import annotations

from pathlib import Path

from testbed.scripts.sandbox import SANDBOX_COMMANDS, format_sandbox_commands, main


def test_sandbox_commands_contain_required_lines_once(capsys: object) -> None:
    """Output contains fallocate, mkfs.ext4, fstab, mount, chown, mkdir once each."""
    rc = main([])
    assert rc == 0

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    output = captured.out
    lines = [line.strip() for line in output.strip().splitlines() if line.strip()]

    assert len(lines) == len(SANDBOX_COMMANDS)
    assert (
        sum("fallocate -l 2G /home/mendro/sandbox.img" in line for line in lines) == 1
    )
    assert sum("mkfs.ext4 -q /home/mendro/sandbox.img" in line for line in lines) == 1
    assert sum("/etc/fstab" in line and "nofail" in line for line in lines) == 1
    assert sum(line == "sudo mount /sandbox" for line in lines) == 1
    assert sum(line == "sudo chown mendro:mendro /sandbox" for line in lines) == 1
    assert (
        sum(
            line
            == "mkdir -p /sandbox/app/tmp /sandbox/app/logs /sandbox/app/config /sandbox/ballast"
            for line in lines
        )
        == 1
    )
    assert output.strip() == format_sandbox_commands().strip()


def test_sandbox_commands_match_runbook_single_source() -> None:
    """Runbook docs/runbooks/v1-5-sandbox-reset.md contains exact SANDBOX_COMMANDS."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    runbook = repo_root / "docs" / "runbooks" / "v1-5-sandbox-reset.md"
    text = runbook.read_text(encoding="utf-8")

    for cmd in SANDBOX_COMMANDS:
        assert f"```\n{cmd}\n```" in text, (
            f"Runbook missing exact single-command block for: {cmd}"
        )
