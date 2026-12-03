"""Tests for V2-3 runner (`mendro.run`): heartbeat, lock, signals, CLI, and AST."""

from __future__ import annotations

import ast
import contextlib
import importlib
import logging
import signal
import sys
from pathlib import Path
from typing import Any

import pytest

from mendro.run import (
    HeartbeatSnapshot,
    InstanceLock,
    InstanceLockError,
    Runner,
    emit_heartbeat,
    format_heartbeat,
    main,
    run_heartbeat_loop,
)


class FakeService:
    """Fake service recording start/stop calls."""

    def __init__(self, name: str, events: list[str], fail_start: bool = False) -> None:
        self._name = name
        self._events = events
        self._fail_start = fail_start

    def start(self) -> None:
        self._events.append(f"start:{self._name}")
        if self._fail_start:
            raise RuntimeError(f"{self._name} start failed")

    def stop(self, wait: bool = True) -> None:
        _ = wait
        self._events.append(f"stop:{self._name}")


class FakeStopSignal:
    """Fake stop signal that runs N wait cycles before returning True."""

    def __init__(self, beats_before_stop: int = 2) -> None:
        self._remaining = beats_before_stop
        self.wait_timeouts: list[float] = []
        self.is_set = False

    def set(self) -> None:
        self.is_set = True

    def wait(self, timeout_s: float) -> bool:
        self.wait_timeouts.append(timeout_s)
        if self.is_set or self._remaining <= 0:
            return True
        self._remaining -= 1
        return False


# --- Heartbeat tests ---


def test_format_heartbeat_matches_contract_and_handles_unknowns() -> None:
    snap = HeartbeatSnapshot(
        ts=1733090400.0,
        samples=1250,
        mode="model",
        incident="none",
        collect_failures=0,
        retrain_ok=1,
        retrain_insufficient=0,
        retrain_starved=0,
        last_trained=1733090340.0,
    )
    line = format_heartbeat(snap)
    expected = (
        "ts=1733090400.0 samples=1250 mode=model incident=none "
        "collect_failures=0 retrain_ok=1 retrain_insufficient=0 "
        "retrain_starved=0 last_trained=1733090340.0"
    )
    assert line == expected

    # Unknown / None values render as "none" without raising
    unknown = HeartbeatSnapshot(
        ts=None,
        samples=0,
        mode="unexpected_mode",
        incident=None,
        collect_failures=0,
        retrain_ok=0,
        retrain_insufficient=0,
        retrain_starved=0,
        last_trained=None,
    )
    bad_line = format_heartbeat(unknown)
    assert "ts=none" in bad_line
    assert "mode=none" in bad_line
    assert "incident=none" in bad_line
    assert "last_trained=none" in bad_line


def test_emit_heartbeat_and_scheduling_resilience() -> None:
    calls = 0
    logged: list[str] = []
    errors: list[str] = []

    def flaky_snapshot() -> HeartbeatSnapshot:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("transient snapshot failure")
        return HeartbeatSnapshot(
            ts=100.0 + calls,
            samples=calls,
            mode="cold_start",
            incident="none",
            collect_failures=0,
            retrain_ok=0,
            retrain_insufficient=0,
            retrain_starved=0,
            last_trained=None,
        )

    stop = FakeStopSignal(beats_before_stop=2)
    # Initial beat + 2 loop beats = 3 calls (2nd fails, 3rd still runs!)
    emit_heartbeat(flaky_snapshot, logged.append, error_fn=errors.append)
    run_heartbeat_loop(
        stop_signal=stop,
        heartbeat_s=60,
        emit_fn=lambda: emit_heartbeat(flaky_snapshot, logged.append, error_fn=errors.append),
    )

    assert calls == 3
    assert len(logged) == 2
    assert len(errors) == 1
    assert stop.wait_timeouts == [60.0, 60.0, 60.0]


def test_emit_heartbeat_logs_traceback_by_default(caplog: pytest.LogCaptureFixture) -> None:
    def boom() -> HeartbeatSnapshot:
        raise RuntimeError("boom snapshot")

    with caplog.at_level("ERROR"):
        ok = emit_heartbeat(boom)

    assert ok is False
    assert any("boom snapshot" in r.message and r.exc_info is not None for r in caplog.records)


# --- Runner start/stop tests ---


def test_runner_starts_detector_first_stops_reverse_and_is_idempotent() -> None:
    events: list[str] = []
    det = FakeService("detector", events)
    col = FakeService("collector", events)
    runner = Runner(collector_service=col, detector_service=det)

    runner.start()
    runner.stop()
    runner.stop()  # idempotent

    assert events == [
        "start:detector",
        "start:collector",
        "stop:collector",
        "stop:detector",
    ]


def test_runner_half_failed_start_stops_only_started_service() -> None:
    events: list[str] = []
    det = FakeService("detector", events)
    col = FakeService("collector", events, fail_start=True)
    runner = Runner(collector_service=col, detector_service=det)

    with pytest.raises(RuntimeError, match="collector start failed"):
        runner.start()

    assert events == [
        "start:detector",
        "start:collector",
        "stop:detector",
    ]


# --- Lock tests ---


def test_instance_lock_flock_reacquire_and_never_deleted(tmp_path: Path) -> None:
    db_path = tmp_path / "mendro.db"
    lock_file = tmp_path / "mendro.db.lock"

    # (c) Pre-existing unheld lock file (simulating crash) still allows acquire
    lock_file.write_text("999999\n", encoding="utf-8")
    lock1 = InstanceLock(db_path)
    lock1.acquire()
    assert lock_file.exists()

    # (a) Second acquire while first is held fails
    lock2 = InstanceLock(db_path)
    with pytest.raises(InstanceLockError, match="already locked"):
        lock2.acquire()

    # (b) Acquire succeeds after release, and (d) lock file is never deleted
    lock1.release()
    assert lock_file.exists()

    lock3 = InstanceLock(db_path)
    lock3.acquire()
    lock3.release()
    assert lock_file.exists()


# --- CLI & Signal tests ---


def test_cli_validation_and_help_before_building_anything() -> None:
    with pytest.raises(SystemExit) as exc_help:
        main(["--help"])
    assert exc_help.value.code == 0

    with pytest.raises(SystemExit) as exc_unknown:
        main(["--unknown-flag"])
    assert exc_unknown.value.code != 0

    assert main(["--heartbeat-s", "0"]) != 0
    assert main(["--heartbeat-s", "3601"]) != 0


def test_cli_signal_registration_and_clean_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mendro.db"
    events: list[str] = []
    registered: dict[int, Any] = {}

    def fake_signal(sig: int, handler: Any) -> Any:
        prev = registered.get(sig, "prev")
        registered[sig] = handler
        return prev

    class SignalStop(FakeStopSignal):
        def wait(self, timeout_s: float) -> bool:
            self.wait_timeouts.append(timeout_s)
            # Trigger SIGTERM handler on first wait
            registered[signal.SIGTERM](signal.SIGTERM, None)
            return self.is_set

    det = FakeService("detector", events)
    col = FakeService("collector", events)

    def fake_runner_factory(*_args: Any, **_kwargs: Any) -> tuple[Runner, Any]:
        return Runner(collector_service=col, detector_service=det), None

    monkeypatch.setattr("mendro.run.build_runner", fake_runner_factory)
    monkeypatch.setattr(
        "mendro.run.snapshot_from_pipeline",
        lambda _p, _c: HeartbeatSnapshot(1.0, 0, "cold_start", "none", 0, 0, 0, 0, None),
    )

    rc = main(
        ["--db-path", str(db_path), "--heartbeat-s", "10"],
        signal_fn=fake_signal,
        stop_signal=SignalStop(),
    )
    assert rc == 0
    assert signal.SIGINT in registered
    assert signal.SIGTERM in registered
    assert events == [
        "start:detector",
        "start:collector",
        "stop:collector",
        "stop:detector",
    ]
    # Lock file persists (released via flock close, never deleted)
    assert (tmp_path / "mendro.db.lock").exists()


def test_main_sets_apscheduler_warning_while_heartbeat_keeps_info(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "mendro.db"
    det = FakeService("detector", [])
    col = FakeService("collector", [])

    monkeypatch.setattr(
        "mendro.run.build_runner",
        lambda *_a, **_kw: (Runner(collector_service=col, detector_service=det), None),
    )
    monkeypatch.setattr(
        "mendro.run.snapshot_from_pipeline",
        lambda _p, _c: HeartbeatSnapshot(1.0, 0, "cold_start", "none", 0, 0, 0, 0, None),
    )

    rc = main(
        ["--db-path", str(db_path), "--log-level", "INFO"],
        signal_fn=lambda _s, _h: None,
        stop_signal=FakeStopSignal(beats_before_stop=0),
    )
    assert rc == 0
    assert logging.getLogger("apscheduler").level == logging.WARNING
    assert logging.getLogger("mendro.run").isEnabledFor(logging.INFO) is True


def test_importing_run_has_no_side_effects() -> None:
    sigint_before = signal.getsignal(signal.SIGINT)
    sigterm_before = signal.getsignal(signal.SIGTERM)
    sys.modules.pop("mendro.run", None)
    mod = importlib.import_module("mendro.run")
    assert mod is not None
    assert signal.getsignal(signal.SIGINT) is sigint_before
    assert signal.getsignal(signal.SIGTERM) is sigterm_before
    _ = contextlib.nullcontext()


def test_run_py_has_zero_deletion_calls() -> None:
    """AST scan: mendro/run.py contains zero deletion calls."""
    run_path = Path(__file__).resolve().parent.parent / "src" / "mendro" / "run.py"
    tree = ast.parse(run_path.read_text(encoding="utf-8"), filename=str(run_path))
    forbidden_names = {"unlink", "rmtree", "remove", "rmdir", "truncate"}
    violations: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in forbidden_names:
                violations.append(f"run.py:{node.lineno}: .{func.attr}()")
            elif isinstance(func, ast.Name) and func.id in forbidden_names:
                violations.append(f"run.py:{node.lineno}: {func.id}()")

    assert not violations, "Deletion calls are forbidden in run.py:\n" + "\n".join(violations)
