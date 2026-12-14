"""Unattended V2 episode driver (testbed-only; never imports mendro)."""

from __future__ import annotations

import argparse
import logging
import os
import random
import re
import subprocess
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from testbed.faults.__main__ import _fault_from_type
from testbed.faults.adapters import build_real_adapters
from testbed.faults.labels import FaultType
from testbed.faults.runner import NoActiveFaultError, start_fault, stop_active_fault
from testbed.sandbox import SandboxGuard, SandboxViolation, guard_from_settings
from testbed.scripts.baseline import BaselineBand, BaselineCheckResult
from testbed.settings import TestbedSettings, load_settings
from testbed.signature.adapters import PsutilMetricsSource, RealResetRunner
from testbed.signature.runner import SAFETY_DISK_PCT, SAFETY_RAM_PCT

# 600 s baseline window from docs/decisions/0012-v2-criteria.md (and mendro.detector.replay.BASELINE_WINDOW_S)
BASELINE_WINDOW_S: int = 600
CLEAN_BASELINE_HOLD_S: int = BASELINE_WINDOW_S + 60  # 660 s continuous clean hold
DEFAULT_BASELINE_TIMEOUT_S: float = 1800.0
DEFAULT_POLL_S: float = 15.0
DEFAULT_STALENESS_S: float = 180.0
DEFAULT_READY_POST_S: float = 600.0
DEFAULT_COOLDOWN_S: float = 900.0
MAX_ATTEMPTS_PER_FAULT: int = 8
MAX_CONSECUTIVE_SKIPPED_DIRTY: int = 3
DEFAULT_MANIFEST_PATH = Path("/var/lib/mendro-testbed/episodes/manifest.json")
NO_HEARTBEAT_MSG = (
    "no fresh heartbeat from mendro-agent.service: "
    "is the agent running, and is this user in the systemd-journal group?"
)

logger = logging.getLogger(__name__)


class HeartbeatPreflightError(RuntimeError):
    """Raised when no fresh heartbeat is available before starting episodes."""


FAULT_CAPS_S: dict[FaultType, float] = {
    FaultType.DISK_TEMP_FILES: 40.0 * 60.0,
    FaultType.DISK_LOGS: 45.0 * 60.0,
    FaultType.MEMORY_LEAK: 30.0 * 60.0,
    FaultType.SERVICE_DOWN: 15.0 * 60.0,
    FaultType.CONFIG_ERROR: 15.0 * 60.0,
}

_HB_RE = re.compile(
    r"ts=(?P<ts>\S+)\s+samples=\d+\s+mode=(?P<mode>cold_start|model)\s+"
    r"incident=(?P<incident>none|open|confirmed)\s+"
)


class Clock(Protocol):
    def time(self) -> float: ...


class Sleeper(Protocol):
    def sleep(self, seconds: float) -> None: ...


class HeartbeatLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: float
    mode: str
    incident: str


class HeartbeatSource(Protocol):
    def read_recent(self) -> list[HeartbeatLine]: ...


class FaultControl(Protocol):
    def start(self, fault_type: FaultType) -> str: ...
    def stop(self, *, abort_ts: float | None = None) -> None: ...


class ResetControl(Protocol):
    def reset(self) -> BaselineCheckResult: ...


class SafetyMetrics(Protocol):
    def sample(self) -> tuple[float, float]: ...


class EpisodeStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    ABORTED = "aborted"
    SKIPPED_DIRTY = "skipped_dirty"


class PlannedEpisode(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int
    block: int
    fault_type: FaultType
    status: EpisodeStatus = EpisodeStatus.PENDING
    run_id: str | None = None


class EpisodeManifest(BaseModel):
    model_config = ConfigDict(frozen=True)

    seed: int
    episodes: tuple[PlannedEpisode, ...]
    stop_reason: str | None = None

    @classmethod
    def load(cls, path: Path) -> EpisodeManifest:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def save_atomic(self, path: Path) -> None:
        content = self.model_dump_json(indent=2) + "\n"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.stem}.",
            suffix=".tmp",
            delete=True,
        ) as tmp:
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)


@dataclass(frozen=True)
class EpisodeDriverConfig:
    manifest_path: Path = DEFAULT_MANIFEST_PATH
    seed: int = 42
    blocks: int = 5
    only: tuple[FaultType, int] | None = None
    baseline_timeout_s: float = DEFAULT_BASELINE_TIMEOUT_S
    poll_s: float = DEFAULT_POLL_S
    staleness_s: float = DEFAULT_STALENESS_S
    ready_post_s: float = DEFAULT_READY_POST_S
    cooldown_s: float = DEFAULT_COOLDOWN_S


def parse_heartbeat_line(line: str) -> HeartbeatLine | None:
    """Parse ts, mode, and incident from a heartbeat log line."""
    m = _HB_RE.search(line)
    if not m:
        return None
    try:
        ts = float(m.group("ts"))
    except ValueError:
        return None
    return HeartbeatLine(ts=ts, mode=m.group("mode"), incident=m.group("incident"))


def build_block_plan(blocks: int, seed: int) -> list[PlannedEpisode]:
    """Build deterministic block-shuffled episode plan."""
    rng = random.Random(seed)
    faults = list(FaultType)
    plan: list[PlannedEpisode] = []
    idx = 0
    for b in range(blocks):
        shuffled = list(faults)
        rng.shuffle(shuffled)
        for ft in shuffled:
            plan.append(PlannedEpisode(index=idx, block=b, fault_type=ft))
            idx += 1
    return plan


def _has_continuous_clean_hold(
    lines: Sequence[HeartbeatLine],
    now: float,
    staleness_s: float,
    hold_s: float,
) -> bool:
    if not lines:
        return False
    ordered = sorted(lines, key=lambda h: h.ts)
    if now - ordered[-1].ts > staleness_s:
        return False
    if ordered[-1].mode != "model" or ordered[-1].incident != "none":
        return False
    window_start = ordered[-1].ts - hold_s
    if ordered[0].ts > window_start:
        return False
    for line in ordered:
        if line.ts >= window_start and (
            line.mode != "model" or line.incident == "confirmed"
        ):
            return False
    return True


def wait_for_clean_baseline(
    *,
    clock: Clock,
    sleeper: Sleeper,
    heartbeats: HeartbeatSource,
    baseline_check: Callable[[], BaselineCheckResult],
    timeout_s: float,
    poll_s: float,
    staleness_s: float,
    hold_s: float,
) -> bool:
    """Wait until heartbeat is continuously clean for hold_s and baseline metrics are in band."""
    deadline = clock.time() + timeout_s
    while True:
        now = clock.time()
        lines = heartbeats.read_recent()
        if (
            _has_continuous_clean_hold(lines, now, staleness_s, hold_s)
            and baseline_check().in_band
        ):
            return True
        if clock.time() >= deadline:
            return False
        sleeper.sleep(poll_s)


def _run_single_episode(
    ep: PlannedEpisode,
    *,
    clock: Clock,
    sleeper: Sleeper,
    heartbeats: HeartbeatSource,
    faults: FaultControl,
    reset_ctrl: ResetControl,
    safety: SafetyMetrics,
    baseline_check: Callable[[], BaselineCheckResult],
    config: EpisodeDriverConfig,
) -> PlannedEpisode:
    clean = wait_for_clean_baseline(
        clock=clock,
        sleeper=sleeper,
        heartbeats=heartbeats,
        baseline_check=baseline_check,
        timeout_s=config.baseline_timeout_s,
        poll_s=config.poll_s,
        staleness_s=config.staleness_s,
        hold_s=float(CLEAN_BASELINE_HOLD_S),
    )
    if not clean:
        return ep.model_copy(update={"status": EpisodeStatus.SKIPPED_DIRTY})

    run_id = faults.start(ep.fault_type)
    onset = clock.time()
    cap_deadline = onset + FAULT_CAPS_S[ep.fault_type]
    confirmed_at: float | None = None
    aborted = False

    while True:
        disk_pct, ram_pct = safety.sample()
        if disk_pct > SAFETY_DISK_PCT or ram_pct > SAFETY_RAM_PCT:
            aborted = True
            break
        now = clock.time()
        if confirmed_at is None:
            recent = heartbeats.read_recent()
            if (
                recent
                and (now - recent[-1].ts <= config.staleness_s)
                and recent[-1].incident == "confirmed"
            ):
                confirmed_at = now
        if confirmed_at is not None and now >= confirmed_at + config.ready_post_s:
            break
        if now >= cap_deadline:
            break
        sleeper.sleep(config.poll_s)

    abort_ts = clock.time() if aborted else None
    faults.stop(abort_ts=abort_ts)
    reset_ctrl.reset()
    sleeper.sleep(config.cooldown_s)

    status = EpisodeStatus.ABORTED if aborted else EpisodeStatus.COMPLETED
    return ep.model_copy(update={"status": status, "run_id": run_id})


def _circuit_breaker_detail(
    heartbeats: HeartbeatSource, now: float, staleness_s: float
) -> str:
    lines = heartbeats.read_recent()
    if lines:
        latest = max(lines, key=lambda h: h.ts)
        if now - latest.ts <= staleness_s:
            return (
                f"baseline stayed dirty (mode={latest.mode}, "
                f"incident={latest.incident})"
            )
    return NO_HEARTBEAT_MSG


def _check_heartbeat_preflight(
    heartbeats: HeartbeatSource, now: float, staleness_s: float
) -> None:
    """Verify at least one fresh heartbeat exists before starting any fault."""
    lines = heartbeats.read_recent()
    if not lines or (now - max(h.ts for h in lines)) > staleness_s:
        print(NO_HEARTBEAT_MSG)
        raise HeartbeatPreflightError(NO_HEARTBEAT_MSG)


def run_episodes(
    *,
    config: EpisodeDriverConfig,
    guard: SandboxGuard,
    clock: Clock,
    sleeper: Sleeper,
    heartbeats: HeartbeatSource,
    faults: FaultControl,
    reset_ctrl: ResetControl,
    safety: SafetyMetrics,
    baseline_check: Callable[[], BaselineCheckResult],
) -> EpisodeManifest:
    """Run or resume episodes with atomic manifest persistence and recovery."""
    guard.require_mounted()

    # On startup/restart, always stop any running fault and reset before continuing.
    faults.stop(abort_ts=None)
    reset_ctrl.reset()

    _check_heartbeat_preflight(heartbeats, clock.time(), config.staleness_s)

    if config.manifest_path.exists():
        manifest = EpisodeManifest.load(config.manifest_path)
    else:
        if config.only is not None:
            ft, count = config.only
            initial = [
                PlannedEpisode(index=i, block=0, fault_type=ft) for i in range(count)
            ]
        else:
            initial = build_block_plan(blocks=config.blocks, seed=config.seed)
        manifest = EpisodeManifest(seed=config.seed, episodes=tuple(initial))
        manifest.save_atomic(config.manifest_path)

    episodes = list(manifest.episodes)
    consecutive_dirty = 0

    def _record_step(ep_result: PlannedEpisode) -> EpisodeManifest | None:
        nonlocal consecutive_dirty, manifest
        if ep_result.status == EpisodeStatus.SKIPPED_DIRTY:
            consecutive_dirty += 1
        else:
            consecutive_dirty = 0
        if consecutive_dirty >= MAX_CONSECUTIVE_SKIPPED_DIRTY:
            detail = _circuit_breaker_detail(
                heartbeats, clock.time(), config.staleness_s
            )
            reason = (
                f"circuit_breaker: {MAX_CONSECUTIVE_SKIPPED_DIRTY} consecutive "
                f"skipped_dirty ({detail})"
            )
            manifest = EpisodeManifest(
                seed=manifest.seed, episodes=tuple(episodes), stop_reason=reason
            )
            manifest.save_atomic(config.manifest_path)
            print(reason)
            return manifest
        manifest = EpisodeManifest(
            seed=manifest.seed, episodes=tuple(episodes), stop_reason=None
        )
        manifest.save_atomic(config.manifest_path)
        return None

    for idx, ep in enumerate(episodes):
        if ep.status != EpisodeStatus.PENDING:
            continue
        updated = _run_single_episode(
            ep,
            clock=clock,
            sleeper=sleeper,
            heartbeats=heartbeats,
            faults=faults,
            reset_ctrl=reset_ctrl,
            safety=safety,
            baseline_check=baseline_check,
            config=config,
        )
        episodes[idx] = updated
        stopped = _record_step(updated)
        if stopped is not None:
            return stopped

    # Rerun skipped_dirty episodes at the end, up to MAX_ATTEMPTS_PER_FAULT per fault.
    attempts: Counter[FaultType] = Counter(ep.fault_type for ep in episodes)
    idx = 0
    while idx < len(episodes):
        ep = episodes[idx]
        if (
            ep.status == EpisodeStatus.SKIPPED_DIRTY
            and attempts[ep.fault_type] < MAX_ATTEMPTS_PER_FAULT
        ):
            attempts[ep.fault_type] += 1
            rerun_ep = _run_single_episode(
                PlannedEpisode(
                    index=len(episodes), block=ep.block, fault_type=ep.fault_type
                ),
                clock=clock,
                sleeper=sleeper,
                heartbeats=heartbeats,
                faults=faults,
                reset_ctrl=reset_ctrl,
                safety=safety,
                baseline_check=baseline_check,
                config=config,
            )
            episodes.append(rerun_ep)
            stopped = _record_step(rerun_ep)
            if stopped is not None:
                return stopped
        idx += 1

    return manifest


class JournalctlHeartbeatSource:
    """Reads latest heartbeat lines from systemd journal for mendro-agent.service."""

    def read_recent(self) -> list[HeartbeatLine]:
        proc = subprocess.run(
            [
                "journalctl",
                "-u",
                "mendro-agent.service",
                "-n",
                "50",
                "--no-pager",
                "-o",
                "cat",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0 or "permission" in proc.stderr.lower():
            logger.warning(
                "journalctl failed (rc=%d): %s", proc.returncode, proc.stderr.strip()
            )
            return []
        lines: list[HeartbeatLine] = []
        for raw in proc.stdout.splitlines():
            parsed = parse_heartbeat_line(raw)
            if parsed is not None:
                lines.append(parsed)
        if not lines:
            logger.warning("no heartbeat lines yet from mendro-agent.service")
        return lines


class _RealClock:
    def time(self) -> float:
        return time.time()


class _RealSleeper:
    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class _RealSafetyMetrics:
    def __init__(self, disk_path: Path) -> None:
        self._source = PsutilMetricsSource()
        self._disk_path = disk_path

    def sample(self) -> tuple[float, float]:
        s = self._source.sample(interval_s=0.1, disk_path=self._disk_path)
        return s.disk_pct, s.ram_pct


class _RealFaultControl:
    def __init__(self, settings: TestbedSettings, guard: SandboxGuard) -> None:
        self._settings = settings
        self._guard = guard
        self._adapters = build_real_adapters(settings=settings, guard=guard)

    def start(self, fault_type: FaultType) -> str:
        fault = _fault_from_type(fault_type, self._adapters)
        label = start_fault(
            fault=fault,
            settings=self._settings,
            guard=self._guard,
            store=self._adapters.store,
            clock=self._adapters.clock,
            metrics=self._adapters.metrics,
            sleeper=self._adapters.sleeper,
            band=BaselineBand(),
        )
        return label.run_id

    def stop(self, *, abort_ts: float | None = None) -> None:
        extra = {"abort_ts": abort_ts} if abort_ts is not None else None
        try:
            stop_active_fault(
                store=self._adapters.store,
                fault_factory=lambda ft: _fault_from_type(ft, self._adapters),
                extra_params=extra,
            )
        except NoActiveFaultError:
            return


def _parse_only(raw: str) -> tuple[FaultType, int]:
    if ":" not in raw:
        raise argparse.ArgumentTypeError("--only must be <fault>:<n>")
    ft_str, count_str = raw.split(":", 1)
    return FaultType(ft_str), int(count_str)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m testbed.episodes",
        description="Unattended V2 episode driver.",
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--blocks", type=int, default=5)
    parser.add_argument("--only", type=_parse_only, default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `python -m testbed.episodes`."""
    args = _parse_args(argv)
    if args.dry_run:
        plan = (
            [
                PlannedEpisode(index=i, block=0, fault_type=args.only[0])
                for i in range(args.only[1])
            ]
            if args.only is not None
            else build_block_plan(blocks=args.blocks, seed=args.seed)
        )
        total_cap_s = sum(
            FAULT_CAPS_S[ep.fault_type] + DEFAULT_COOLDOWN_S for ep in plan
        )
        print(f"Dry run: {len(plan)} episodes, seed={args.seed}")
        for ep in plan:
            print(
                f"  #{ep.index:02d} block={ep.block} fault={ep.fault_type.value} "
                f"cap={int(FAULT_CAPS_S[ep.fault_type])}s"
            )
        print(f"estimated_max_duration={total_cap_s / 3600.0:.2f}h")
        return 0

    settings = load_settings()
    guard = guard_from_settings(settings)
    try:
        guard.require_mounted()
    except SandboxViolation as exc:
        print(f"Error: {exc}")
        return 1

    adapters = build_real_adapters(settings=settings, guard=guard)
    reset_runner = RealResetRunner(settings=settings, guard=guard, adapters=adapters)
    cfg = EpisodeDriverConfig(
        manifest_path=args.manifest,
        seed=args.seed,
        blocks=args.blocks,
        only=args.only,
    )
    try:
        manifest = run_episodes(
            config=cfg,
            guard=guard,
            clock=_RealClock(),
            sleeper=_RealSleeper(),
            heartbeats=JournalctlHeartbeatSource(),
            faults=_RealFaultControl(settings=settings, guard=guard),
            reset_ctrl=reset_runner,
            safety=_RealSafetyMetrics(settings.sandbox_root),
            baseline_check=reset_runner.reset,
        )
    except HeartbeatPreflightError:
        return 1
    if manifest.stop_reason is not None:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
