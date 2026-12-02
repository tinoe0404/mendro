"""Agent runner entrypoint (`python -m mendro.run`): lifecycle, lock, and heartbeat."""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import signal
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from mendro.config.loader import DEFAULT_POLICY_PATH, load_policy
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.detector.types import DetectionMode
from mendro.main import Pipeline, build_pipeline, thresholds_from_policy
from mendro.models.clock import Clock, SystemClock

DEFAULT_HEARTBEAT_S = 60
MIN_HEARTBEAT_S = 1
MAX_HEARTBEAT_S = 3600

_VALID_MODES = frozenset({"cold_start", "model"})
_VALID_INCIDENTS = frozenset({"none", "open", "confirmed"})

logger = logging.getLogger(__name__)


class ServiceLike(Protocol):
    """Minimal start/stop protocol for pipeline services."""

    def start(self) -> None: ...
    def stop(self, wait: bool = True) -> None: ...


class StopSignal(Protocol):
    """Protocol for an interruptible wait/stop signal."""

    def set(self) -> None: ...
    def wait(self, timeout_s: float) -> bool: ...


class _ThreadingStopSignal:
    def __init__(self) -> None:
        self._event = threading.Event()

    def set(self) -> None:
        self._event.set()

    def wait(self, timeout_s: float) -> bool:
        return self._event.wait(timeout=timeout_s)


class InstanceLockError(RuntimeError):
    """Raised when the runner DB lock is already held or stale."""


def _remove_owned_lock_file(lock_path: Path) -> None:
    """Remove the lock file owned by this runner instance.

    This is the ONLY function in mendro/run.py permitted to delete a file.
    """
    lock_path.unlink()


class InstanceLock:
    """Exclusive single-instance lock file next to --db-path."""

    def __init__(self, db_path: Path | str) -> None:
        self._lock_path = Path(f"{db_path}.lock")
        self._acquired = False

    @property
    def lock_path(self) -> Path:
        return self._lock_path

    def acquire(self) -> None:
        """Create lock file exclusively; refuse if active or stale lock exists."""
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(
                str(self._lock_path),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError as exc:
            detail = self._describe_existing_lock()
            raise InstanceLockError(detail) from exc
        try:
            os.write(fd, f"{os.getpid()}\n".encode())
        finally:
            os.close(fd)
        self._acquired = True

    def _describe_existing_lock(self) -> str:
        try:
            raw = self._lock_path.read_text(encoding="utf-8").strip()
            pid = int(raw)
        except (OSError, ValueError):
            return (
                f"Refusing start: lock file '{self._lock_path}' already exists (unreadable/stale)."
            )
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return (
                f"Refusing start: stale lock file '{self._lock_path}' from dead PID {pid}. "
                "Inspect and remove manually after verifying no runner is active."
            )
        except PermissionError:
            return f"Refusing start: '{self._lock_path}' is already locked by PID {pid}."
        return f"Refusing start: '{self._lock_path}' is already locked by active PID {pid}."

    def release(self) -> None:
        """Remove the lock file only if this instance acquired it."""
        if not self._acquired:
            return
        self._acquired = False
        if self._lock_path.exists():
            _remove_owned_lock_file(self._lock_path)


@dataclass(frozen=True)
class HeartbeatSnapshot:
    """Values rendered into one key=value heartbeat line."""

    ts: float | None
    samples: int
    mode: str | None
    incident: str | None
    collect_failures: int
    retrain_ok: int
    retrain_insufficient: int
    retrain_starved: int
    last_trained: float | None


def _fmt_ts(val: float | None) -> str:
    return "none" if val is None else f"{val:.1f}"


def format_heartbeat(snapshot: HeartbeatSnapshot) -> str:
    """Format a HeartbeatSnapshot as a 9-field key=value line per docs/heartbeat_format.md."""
    mode_str = snapshot.mode if snapshot.mode in _VALID_MODES else "none"
    incident_str = snapshot.incident if snapshot.incident in _VALID_INCIDENTS else "none"
    return (
        f"ts={_fmt_ts(snapshot.ts)} "
        f"samples={snapshot.samples} "
        f"mode={mode_str} "
        f"incident={incident_str} "
        f"collect_failures={snapshot.collect_failures} "
        f"retrain_ok={snapshot.retrain_ok} "
        f"retrain_insufficient={snapshot.retrain_insufficient} "
        f"retrain_starved={snapshot.retrain_starved} "
        f"last_trained={_fmt_ts(snapshot.last_trained)}"
    )


def snapshot_from_pipeline(pipeline: Pipeline, clock: Clock) -> HeartbeatSnapshot:
    """Read current counters and detector state into a HeartbeatSnapshot."""
    c_stats = pipeline.collector_service.stats()
    d_stats = pipeline.detector_service.stats()
    det = pipeline.detector
    mode = "model" if det.mode == DetectionMode.MODEL else "cold_start"
    if det.incident_confirmed:
        incident = "confirmed"
    elif det.incident_open:
        incident = "open"
    else:
        incident = "none"
    return HeartbeatSnapshot(
        ts=clock.now(),
        samples=c_stats.stored,
        mode=mode,
        incident=incident,
        collect_failures=c_stats.collect_failures,
        retrain_ok=d_stats.retrain_successes,
        retrain_insufficient=d_stats.insufficient_data,
        retrain_starved=d_stats.starved,
        last_trained=d_stats.last_trained_at,
    )


def emit_heartbeat(
    build_snapshot: Callable[[], HeartbeatSnapshot],
    log_fn: Callable[[str], None] = logger.info,
    error_fn: Callable[[str], None] = logger.error,
) -> bool:
    """Emit one heartbeat line; never raises on snapshot/format failure."""
    try:
        line = format_heartbeat(build_snapshot())
        log_fn(line)
    except Exception as exc:  # noqa: BLE001
        # Heartbeat must never crash the agent; log one error line and continue.
        error_fn(f"heartbeat_error={exc}")
        return False
    return True


def run_heartbeat_loop(
    stop_signal: StopSignal,
    heartbeat_s: int,
    emit_fn: Callable[[], Any],
) -> None:
    """Wait in heartbeat_s intervals until stop_signal triggers."""
    while not stop_signal.wait(float(heartbeat_s)):
        emit_fn()


class Runner:
    """Manages ordered start/stop of DetectorService and CollectorService."""

    def __init__(
        self,
        collector_service: ServiceLike,
        detector_service: ServiceLike,
    ) -> None:
        self._collector = collector_service
        self._detector = detector_service
        self._detector_started = False
        self._collector_started = False

    def start(self) -> None:
        """Start detector first, then collector; roll back on halfway failure."""
        self._detector.start()
        self._detector_started = True
        try:
            self._collector.start()
            self._collector_started = True
        except Exception:
            # Roll back already-started detector service before propagating failure.
            self.stop()
            raise

    def stop(self) -> None:
        """Stop collector first, then detector (idempotent)."""
        if self._collector_started:
            self._collector.stop(wait=True)
            self._collector_started = False
        if self._detector_started:
            self._detector.stop(wait=True)
            self._detector_started = False


def build_runner(
    collector_settings: CollectorSettings,
    detector_settings: DetectorSettings,
    thresholds: Mapping[str, float],
    stack: contextlib.ExitStack,
    clock: Clock | None = None,
    pipeline_factory: Callable[..., Pipeline] = build_pipeline,
) -> tuple[Runner, Pipeline]:
    """Pure wiring of Pipeline into a Runner with ordered start/stop."""
    pipeline = pipeline_factory(
        collector_settings=collector_settings,
        detector_settings=detector_settings,
        thresholds=thresholds,
        stack=stack,
        clock=clock,
    )
    return (
        Runner(
            collector_service=pipeline.collector_service,
            detector_service=pipeline.detector_service,
        ),
        pipeline,
    )


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    defaults = CollectorSettings()
    parser = argparse.ArgumentParser(
        prog="python -m mendro.run",
        description="Run the Mendro collector and detector pipeline.",
    )
    parser.add_argument("--db-path", default=defaults.db_path)
    parser.add_argument("--disk-path", default=defaults.disk_path)
    parser.add_argument("--interval-s", type=float, default=defaults.interval_s)
    parser.add_argument("--policy", default=str(DEFAULT_POLICY_PATH))
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    parser.add_argument("--heartbeat-s", type=int, default=DEFAULT_HEARTBEAT_S)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    signal_fn: Callable[[int, Any], Any] = signal.signal,
    stop_signal: StopSignal | None = None,
) -> int:
    """CLI entrypoint for `python -m mendro.run`."""
    args = _parse_args(argv)

    if not (MIN_HEARTBEAT_S <= args.heartbeat_s <= MAX_HEARTBEAT_S):
        print(
            f"Error: --heartbeat-s must be between {MIN_HEARTBEAT_S} and {MAX_HEARTBEAT_S}, "
            f"got {args.heartbeat_s}."
        )
        return 1
    if args.interval_s <= 0:
        print(f"Error: --interval-s must be > 0, got {args.interval_s}.")
        return 1

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    collector_settings = CollectorSettings(
        db_path=args.db_path,
        disk_path=args.disk_path,
        interval_s=args.interval_s,
    )
    detector_settings = DetectorSettings()
    policy = load_policy(args.policy)
    thresholds = thresholds_from_policy(policy)
    clock = SystemClock()

    lock = InstanceLock(args.db_path)
    try:
        lock.acquire()
    except InstanceLockError as exc:
        logger.error(str(exc))
        return 1

    active_stop = stop_signal if stop_signal is not None else _ThreadingStopSignal()

    def _on_signal(_signum: int, _frame: Any) -> None:
        active_stop.set()

    prev_int = signal_fn(signal.SIGINT, _on_signal)
    prev_term = signal_fn(signal.SIGTERM, _on_signal)

    try:
        with contextlib.ExitStack() as stack:
            runner, pipeline = build_runner(
                collector_settings,
                detector_settings,
                thresholds,
                stack,
                clock=clock,
            )
            runner.start()
            try:
                emit_heartbeat(lambda: snapshot_from_pipeline(pipeline, clock))
                run_heartbeat_loop(
                    stop_signal=active_stop,
                    heartbeat_s=args.heartbeat_s,
                    emit_fn=lambda: emit_heartbeat(lambda: snapshot_from_pipeline(pipeline, clock)),
                )
            finally:
                runner.stop()
    except Exception:
        logger.exception("Unhandled error in mendro.run")
        return 1
    finally:
        signal_fn(signal.SIGINT, prev_int)
        signal_fn(signal.SIGTERM, prev_term)
        lock.release()

    logger.info("mendro.run stopped cleanly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
