"""Single source of truth for the 2 GB sandbox creation commands."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

SANDBOX_COMMANDS: tuple[str, ...] = (
    "fallocate -l 2G /home/mendro/sandbox.img",
    "mkfs.ext4 -q /home/mendro/sandbox.img",
    "sudo mkdir -p /sandbox",
    "echo '/home/mendro/sandbox.img /sandbox ext4 loop,defaults,nofail 0 0' | sudo tee -a /etc/fstab",
    "sudo mount /sandbox",
    "sudo chown mendro:mendro /sandbox",
    "mkdir -p /sandbox/app/tmp /sandbox/app/logs /sandbox/app/config /sandbox/ballast",
)


def format_sandbox_commands(commands: Sequence[str] = SANDBOX_COMMANDS) -> str:
    """Format the sandbox setup commands for printing."""
    return "\n".join(commands)


def main(argv: Sequence[str] | None = None) -> int:
    """Print the sandbox setup commands without executing anything."""
    parser = argparse.ArgumentParser(
        prog="python -m testbed.scripts.sandbox",
        description="Print the exact commands to create and mount the 2 GB sandbox.",
    )
    parser.parse_args(argv)
    print(format_sandbox_commands())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
