"""Idempotent ballast file generator for the sandbox filesystem."""

from __future__ import annotations

import argparse
import math
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from testbed.sandbox import SandboxGuard, guard_from_settings
from testbed.settings import TestbedSettings, load_settings

DEFAULT_TARGET_PCT = 50.0
MIN_TARGET_PCT = 10.0
MAX_TARGET_PCT = 80.0
BALLAST_FILENAME = "ballast.bin"
_CHUNK_SIZE = 1024 * 1024  # 1 MiB

DiskUsageFn = Callable[[Path], tuple[int, int]]


@dataclass(frozen=True)
class BallastResult:
    """Result of ensuring the sandbox ballast file."""

    path: Path
    target_pct: float
    size_bytes: int
    changed: bool


def validate_target_pct(target_pct: float) -> float:
    """Validate that target_pct is finite and within [10, 80]."""
    if math.isnan(target_pct) or not (MIN_TARGET_PCT <= target_pct <= MAX_TARGET_PCT):
        raise ValueError(
            f"target_pct must be between {MIN_TARGET_PCT} and {MAX_TARGET_PCT}, got {target_pct}"
        )
    return float(target_pct)


def compute_ballast_bytes(
    total_bytes: int,
    used_bytes: int,
    target_pct: float,
    existing_ballast_bytes: int = 0,
) -> int:
    """Compute desired ballast file size in bytes to reach target_pct."""
    validate_target_pct(target_pct)
    if total_bytes <= 0:
        raise ValueError(f"total_bytes must be positive, got {total_bytes}")
    base_used = max(0, used_bytes - existing_ballast_bytes)
    target_used = int(total_bytes * (target_pct / 100.0))
    return max(0, target_used - base_used)


def _default_disk_usage(path: Path) -> tuple[int, int]:
    usage = shutil.disk_usage(path)
    return int(usage.total), int(usage.used)


def _write_zero_file(path: Path, size_bytes: int) -> None:
    """Write real zero bytes in bounded chunks so ext4 counts allocated blocks."""
    remaining = size_bytes
    zero_chunk = b"\x00" * min(_CHUNK_SIZE, size_bytes)
    with path.open("wb") as handle:
        while remaining > 0:
            to_write = min(len(zero_chunk), remaining)
            handle.write(zero_chunk[:to_write])
            remaining -= to_write


def ensure_ballast(
    settings: TestbedSettings,
    guard: SandboxGuard,
    target_pct: float = DEFAULT_TARGET_PCT,
    disk_usage: DiskUsageFn = _default_disk_usage,
    dry_run: bool = False,
) -> BallastResult:
    """Ensure the ballast file brings disk usage to target_pct idempotently."""
    validated_pct = validate_target_pct(target_pct)
    ballast_dir = guard.resolve(settings.ballast_dir)
    target_path = guard.resolve(ballast_dir / BALLAST_FILENAME)

    total_bytes, used_bytes = disk_usage(guard.root)
    existing_bytes = target_path.stat().st_size if target_path.exists() else 0
    target_used = int(total_bytes * (validated_pct / 100.0))

    if used_bytes >= target_used:
        return BallastResult(
            path=target_path,
            target_pct=validated_pct,
            size_bytes=existing_bytes,
            changed=False,
        )

    desired_bytes = compute_ballast_bytes(
        total_bytes=total_bytes,
        used_bytes=used_bytes,
        target_pct=validated_pct,
        existing_ballast_bytes=existing_bytes,
    )

    if desired_bytes == existing_bytes:
        return BallastResult(
            path=target_path,
            target_pct=validated_pct,
            size_bytes=existing_bytes,
            changed=False,
        )

    if not dry_run:
        ballast_dir.mkdir(parents=True, exist_ok=True)
        _write_zero_file(target_path, desired_bytes)

    return BallastResult(
        path=target_path,
        target_pct=validated_pct,
        size_bytes=desired_bytes,
        changed=True,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for creating/verifying the sandbox ballast file."""
    parser = argparse.ArgumentParser(
        prog="python -m testbed.scripts.ballast",
        description="Create or verify the sandbox ballast file.",
    )
    parser.add_argument(
        "--target-pct",
        type=float,
        default=DEFAULT_TARGET_PCT,
        help=f"Target disk usage percentage ({MIN_TARGET_PCT}-{MAX_TARGET_PCT}, default {DEFAULT_TARGET_PCT}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute ballast size without writing to disk.",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    guard = guard_from_settings(settings)
    guard.require_mounted()

    result = ensure_ballast(
        settings=settings,
        guard=guard,
        target_pct=args.target_pct,
        dry_run=args.dry_run,
    )
    print(
        f"ballast: path={result.path} target_pct={result.target_pct:.1f}% "
        f"size_bytes={result.size_bytes} changed={result.changed}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
