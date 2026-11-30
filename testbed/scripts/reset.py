"""Idempotent sandbox reset planner, executor, and CLI."""

from __future__ import annotations

import argparse
import os
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from testbed.sandbox import SandboxGuard, SandboxViolation, guard_from_settings
from testbed.scripts.adapters import build_real_adapters
from testbed.scripts.baseline import BaselineBand, BaselineCheckResult, verify_baseline
from testbed.scripts.ports import MetricsReader, ServiceControl, Sleeper
from testbed.settings import TestbedSettings, load_settings

GOOD_CONFIG_NAME = "settings.yaml.good"
DEFAULT_WAIT_S = 5.0


@dataclass(frozen=True)
class DirectoryListing:
    """Direct children of tmp_dir and logs_dir to be cleared on reset."""

    tmp_entries: tuple[Path, ...] = ()
    logs_entries: tuple[Path, ...] = ()


@dataclass(frozen=True)
class ResetStep:
    """A single ordered step in a ResetPlan."""

    kind: str
    target: str


@dataclass(frozen=True)
class ResetPlan:
    """Immutable ordered plan for resetting the testbed sandbox."""

    steps: tuple[ResetStep, ...]
    tmp_targets: tuple[Path, ...]
    logs_targets: tuple[Path, ...]
    good_config: Path
    config_file: Path
    wait_s: float = DEFAULT_WAIT_S


def scan_cleanup_dirs(settings: TestbedSettings) -> DirectoryListing:
    """List direct children of tmp_dir and logs_dir without following symlinks."""
    tmp_entries = (
        tuple(sorted(settings.tmp_dir.iterdir())) if settings.tmp_dir.is_dir() else ()
    )
    logs_entries = (
        tuple(sorted(settings.logs_dir.iterdir())) if settings.logs_dir.is_dir() else ()
    )
    return DirectoryListing(tmp_entries=tmp_entries, logs_entries=logs_entries)


def plan_reset(
    settings: TestbedSettings,
    listing: DirectoryListing,
    wait_s: float = DEFAULT_WAIT_S,
) -> ResetPlan:
    """Build an immutable ordered ResetPlan from settings and directory listing."""
    good_config = settings.config_dir / GOOD_CONFIG_NAME
    steps = (
        ResetStep("stop_service", "shopload.service"),
        ResetStep("stop_service", "shopapp.service"),
        ResetStep("empty_dir", str(settings.tmp_dir)),
        ResetStep("empty_dir", str(settings.logs_dir)),
        ResetStep("restore_config", str(settings.config_file)),
        ResetStep("start_service", "postgresql.service"),
        ResetStep("start_service", "shopapp.service"),
        ResetStep("start_service", "shopload.service"),
        ResetStep("wait", f"{wait_s:.1f}s"),
        ResetStep("verify_baseline", str(settings.sandbox_root)),
    )
    return ResetPlan(
        steps=steps,
        tmp_targets=listing.tmp_entries,
        logs_targets=listing.logs_entries,
        good_config=good_config,
        config_file=settings.config_file,
        wait_s=wait_s,
    )


def _clear_directory_targets(
    parent_dir: Path,
    targets: Sequence[Path],
    guard: SandboxGuard,
) -> None:
    """Validate and delete direct children of parent_dir inside the sandbox.

    This is the ONLY function in testbed/scripts/ permitted to delete files or
    directories. It never deletes parent_dir itself, never follows symlinks,
    and validates all targets before deleting any.
    """
    resolved_parent = guard.resolve(parent_dir)

    validated: list[Path] = []
    for target in targets:
        if target.is_symlink():
            if guard.resolve(target.parent) != resolved_parent:
                raise SandboxViolation(
                    f"Refusing to unlink symlink '{target}': not a direct child of '{resolved_parent}'."
                )
            validated.append(target)
        else:
            resolved_target = guard.resolve(target)
            if resolved_target.parent != resolved_parent:
                raise SandboxViolation(
                    f"Refusing to delete '{target}': not a direct child of '{resolved_parent}'."
                )
            validated.append(resolved_target)

    for entry in validated:
        if entry.is_symlink() or not entry.is_dir():
            entry.unlink()
        else:
            for root_str, dirnames, filenames in os.walk(
                entry, topdown=False, followlinks=False
            ):
                root_path = Path(root_str)
                guard.resolve(root_path)
                for fname in filenames:
                    (root_path / fname).unlink()
                for dname in dirnames:
                    sub = root_path / dname
                    if sub.is_symlink():
                        sub.unlink()
                    else:
                        sub.rmdir()
            entry.rmdir()


def seed_good_config(
    settings: TestbedSettings,
    guard: SandboxGuard,
    source: Path | None = None,
) -> Path:
    """Copy docs/examples/settings.yaml to settings.yaml.good inside the sandbox."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    src_path = (
        source
        if source is not None
        else repo_root / "docs" / "examples" / "settings.yaml"
    )
    if not src_path.is_file():
        raise FileNotFoundError(f"Example settings file not found: {src_path}")

    resolved_config_dir = guard.resolve(settings.config_dir)
    resolved_config_dir.mkdir(parents=True, exist_ok=True)
    good_dest = guard.resolve(resolved_config_dir / GOOD_CONFIG_NAME)
    shutil.copyfile(src_path, good_dest)
    return good_dest


def execute_reset(
    plan: ResetPlan,
    settings: TestbedSettings,
    guard: SandboxGuard,
    services: ServiceControl,
    metrics: MetricsReader,
    sleeper: Sleeper,
    band: BaselineBand | None = None,
) -> BaselineCheckResult:
    """Execute a ResetPlan through injected ports and verify the baseline band."""
    resolved_band = band if band is not None else BaselineBand()
    resolved_good = guard.resolve(plan.good_config)
    if not resolved_good.is_file():
        raise FileNotFoundError(
            f"Refusing reset: known-good config '{resolved_good}' is missing. "
            "Run with --seed first."
        )
    resolved_config = guard.resolve(plan.config_file)

    services.stop("shopload.service")
    services.stop("shopapp.service")

    _clear_directory_targets(settings.tmp_dir, plan.tmp_targets, guard)
    _clear_directory_targets(settings.logs_dir, plan.logs_targets, guard)

    shutil.copyfile(resolved_good, resolved_config)

    services.start("postgresql.service")
    services.start("shopapp.service")
    services.start("shopload.service")

    sleeper.sleep(plan.wait_s)

    return verify_baseline(
        metrics=metrics,
        sleeper=sleeper,
        disk_path=guard.resolve(settings.sandbox_root),
        band=resolved_band,
    )


def _build_adapters() -> tuple[ServiceControl, MetricsReader, Sleeper]:
    """Construct real OS adapters (isolated for clean CLI testing)."""
    return build_real_adapters()


def _format_plan(plan: ResetPlan) -> str:
    lines = ["ResetPlan:"]
    for idx, step in enumerate(plan.steps, start=1):
        lines.append(f"  {idx}. {step.kind}: {step.target}")
    return "\n".join(lines)


def _format_baseline(result: BaselineCheckResult) -> str:
    lines = [f"Baseline check (attempts={result.attempts}, in_band={result.in_band}):"]
    for item in (result.cpu, result.ram, result.disk):
        status = "OK" if item.in_band else "OUT_OF_BAND"
        lines.append(
            f"  {item.name}: {item.value:.2f}% "
            f"(band {item.min_val:.1f}%..{item.max_val:.1f}%) [{status}]"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for resetting the testbed sandbox."""
    parser = argparse.ArgumentParser(
        prog="python -m testbed.scripts.reset",
        description="Restore clean sandbox state and verify baseline metrics.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the reset plan and exit without executing.",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Seed settings.yaml.good from docs/examples/settings.yaml and exit.",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    guard = guard_from_settings(settings)
    guard.require_mounted()

    if args.seed:
        dest = seed_good_config(settings, guard)
        print(f"Seeded known-good config at {dest}")
        return 0

    listing = scan_cleanup_dirs(settings)
    plan = plan_reset(settings, listing)

    if args.dry_run:
        print(_format_plan(plan))
        return 0

    services, metrics, sleeper = _build_adapters()
    result = execute_reset(
        plan=plan,
        settings=settings,
        guard=guard,
        services=services,
        metrics=metrics,
        sleeper=sleeper,
        band=BaselineBand(),
    )
    print(_format_baseline(result))
    return 0 if result.in_band else 1


if __name__ == "__main__":
    raise SystemExit(main())
