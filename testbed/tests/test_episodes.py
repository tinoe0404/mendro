"""Tests for unattended episode driver (testbed/episodes.py)."""

from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from testbed.episodes import (
    BASELINE_WINDOW_S,
    CLEAN_BASELINE_HOLD_S,
    FAULT_CAPS_S,
    EpisodeDriverConfig,
    EpisodeManifest,
    EpisodeStatus,
    HeartbeatLine,
    HeartbeatPreflightError,
    JournalctlHeartbeatSource,
    build_block_plan,
    main,
    parse_heartbeat_line,
    run_episodes,
    wait_for_clean_baseline,
)
from testbed.faults.labels import FaultMode, FaultType, LabelStore
from testbed.sandbox import SandboxGuard, SandboxNotMounted
from testbed.scripts.baseline import BaselineCheckResult, MetricCheckResult
from testbed.tests.conftest import FakeClock

_REPO_ROOT = Path(__file__).resolve().parents[2]


class FakeSleeper:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.slept: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.clock.advance(seconds)


class FakeSafetyMetrics:
    def __init__(self, script: list[tuple[float, float]] | None = None) -> None:
        self._script = list(script) if script else [(50.0, 10.0)]
        self._idx = 0

    def sample(self) -> tuple[float, float]:
        val = self._script[min(self._idx, len(self._script) - 1)]
        self._idx += 1
        return val


class FakeHeartbeatSource:
    def __init__(
        self, clock: FakeClock, lines: list[HeartbeatLine] | None = None
    ) -> None:
        self._clock = clock
        self._lines = lines
        self.mode = "model"
        self.incident = "none"

    def read_recent(self) -> list[HeartbeatLine]:
        if self._lines is not None:
            return list(self._lines)
        now = self._clock.time()
        return [
            HeartbeatLine(ts=now - 700.0, mode=self.mode, incident=self.incident),
            HeartbeatLine(ts=now - 5.0, mode=self.mode, incident=self.incident),
        ]


class FakeFaultControl:
    def __init__(self, store: LabelStore, clock: FakeClock) -> None:
        self.store = store
        self.clock = clock
        self.started: list[FaultType] = []
        self.stopped: int = 0
        self.active_run_id: str | None = None
        self.kill_on_step: str | None = None

    def start(self, fault_type: FaultType) -> str:
        if self.kill_on_step == "before_start":
            raise RuntimeError("simulated kill before start")
        self.clock.advance(1.0)
        run_id = f"{fault_type.value}-{int(self.clock.time())}"
        self.store.start(run_id, fault_type, FaultMode.ACCELERATED, {"k": 1})
        self.started.append(fault_type)
        self.active_run_id = run_id
        if self.kill_on_step == "during_fault":
            raise RuntimeError("simulated kill during fault")
        return run_id

    def stop(self, *, abort_ts: float | None = None) -> None:
        self.stopped += 1
        extra = {"abort_ts": abort_ts} if abort_ts is not None else None
        for run_id in self.store.list_runs():
            lbl = self.store.load(run_id)
            if lbl.end_ts is None:
                self.clock.advance(1.0)
                self.store.complete(run_id, extra_params=extra)
        self.active_run_id = None
        if self.kill_on_step == "after_stop":
            raise RuntimeError("simulated kill after stop")


class FakeResetControl:
    def __init__(self, *, in_band: bool = True, kill_on_reset: bool = False) -> None:
        self.in_band = in_band
        self.kill_on_reset = kill_on_reset
        self.calls = 0

    def reset(self) -> BaselineCheckResult:
        self.calls += 1
        if self.kill_on_reset:
            raise RuntimeError("simulated kill during reset")
        return BaselineCheckResult(
            cpu=MetricCheckResult("cpu_pct", 25.0, 20.0, 32.0, self.in_band),
            ram=MetricCheckResult("ram_pct", 10.0, 1.0, 60.0, self.in_band),
            disk=MetricCheckResult("disk_pct", 50.0, 40.0, 60.0, self.in_band),
            attempts=1,
        )


def _mounted_guard(tmp_path: Path) -> SandboxGuard:
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir(exist_ok=True)
    return SandboxGuard(root=sandbox, is_mount=lambda p: Path(p) == sandbox)


class TestConstantsAndBoundaries:
    def test_baseline_window_matches_0012(self) -> None:
        text = (_REPO_ROOT / "docs" / "decisions" / "0012-v2-criteria.md").read_text(
            encoding="utf-8"
        )
        m = re.search(
            r"`?(\d+)`?\s+minutes\s+\(`(\d+)\s+s`\)\s+before\s+`onset_ts`", text
        )
        assert m is not None
        assert int(m.group(2)) == BASELINE_WINDOW_S
        assert CLEAN_BASELINE_HOLD_S == BASELINE_WINDOW_S + 60

    def test_testbed_episodes_never_imports_mendro(self) -> None:
        ep_path = _REPO_ROOT / "testbed" / "episodes.py"
        tree = ast.parse(ep_path.read_text(encoding="utf-8"), filename=str(ep_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("mendro")
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("mendro")


class TestPlanningAndHeartbeat:
    def test_seeded_shuffle_is_balanced_per_block(self) -> None:
        plan_a = build_block_plan(blocks=5, seed=42)
        plan_b = build_block_plan(blocks=5, seed=42)
        assert plan_a == plan_b
        assert len(plan_a) == 25
        for b in range(5):
            block_faults = [ep.fault_type for ep in plan_a[b * 5 : (b + 1) * 5]]
            assert set(block_faults) == set(FaultType)

    def test_parses_heartbeat_and_rejects_malformed(self) -> None:
        line = (
            "ts=1733090400.0 samples=1250 mode=model incident=none collect_failures=0 "
            "retrain_ok=1 retrain_insufficient=0 retrain_starved=0 last_trained=1733090340.0"
        )
        parsed = parse_heartbeat_line(line)
        assert parsed is not None
        assert parsed.ts == 1733090400.0
        assert parsed.mode == "model"
        assert parsed.incident == "none"
        assert parse_heartbeat_line("garbage line") is None

    def test_clean_baseline_requires_660s_continuous_none_and_model(
        self, tmp_path: Path
    ) -> None:
        clock = FakeClock(start=2000.0)
        sleeper = FakeSleeper(clock)
        hb = FakeHeartbeatSource(
            clock,
            lines=[
                HeartbeatLine(ts=1500.0, mode="model", incident="none"),
                HeartbeatLine(ts=1995.0, mode="model", incident="none"),
            ],
        )
        reset = FakeResetControl(in_band=True)
        # Only 495s (< 660s) so far -> keeps polling until timeout at 1800s if history stays short
        ok = wait_for_clean_baseline(
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            baseline_check=reset.reset,
            timeout_s=30.0,
            poll_s=15.0,
            staleness_s=180.0,
            hold_s=660.0,
        )
        assert ok is False

    def test_transient_open_in_hold_passes_but_confirmed_fails(self) -> None:
        clock = FakeClock(start=1710.0)
        sleeper = FakeSleeper(clock)
        reset = FakeResetControl(in_band=True)
        hb_transient = FakeHeartbeatSource(
            clock,
            lines=[
                HeartbeatLine(ts=1000.0, mode="model", incident="none"),
                HeartbeatLine(ts=1300.0, mode="model", incident="open"),
                HeartbeatLine(ts=1700.0, mode="model", incident="none"),
            ],
        )
        assert (
            wait_for_clean_baseline(
                clock=clock,
                sleeper=sleeper,
                heartbeats=hb_transient,
                baseline_check=reset.reset,
                timeout_s=30.0,
                poll_s=15.0,
                staleness_s=180.0,
                hold_s=660.0,
            )
            is True
        )

        hb_confirmed = FakeHeartbeatSource(
            clock,
            lines=[
                HeartbeatLine(ts=1000.0, mode="model", incident="none"),
                HeartbeatLine(ts=1300.0, mode="model", incident="confirmed"),
                HeartbeatLine(ts=1700.0, mode="model", incident="none"),
            ],
        )
        assert (
            wait_for_clean_baseline(
                clock=clock,
                sleeper=sleeper,
                heartbeats=hb_confirmed,
                baseline_check=reset.reset,
                timeout_s=30.0,
                poll_s=15.0,
                staleness_s=180.0,
                hold_s=660.0,
            )
            is False
        )


class TestDriverExecution:
    def test_refuses_when_sandbox_not_mounted(self, tmp_path: Path) -> None:
        guard = SandboxGuard(root=tmp_path / "sandbox", is_mount=lambda _: False)
        with pytest.raises(SandboxNotMounted):
            guard.require_mounted()

    def test_dry_run_prints_plan_and_runs_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc = main(["--dry-run", "--seed", "42"])
        assert rc == 0
        out = capsys.readouterr().out
        assert "disk_temp_files" in out
        assert "cap=" in out
        assert "estimated_max_duration" in out

    def test_manifest_atomic_write_and_resume_across_kill_points(
        self, tmp_path: Path
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock)
        safety = FakeSafetyMetrics([(50.0, 10.0)])

        for kill_point in ("before_start", "during_fault", "after_stop"):
            fc = FakeFaultControl(store, clock)
            fc.kill_on_step = kill_point
            rc_ctrl = FakeResetControl(in_band=True)
            cfg = EpisodeDriverConfig(
                manifest_path=manifest_path,
                seed=1,
                only=(FaultType.CONFIG_ERROR, 1),
            )
            with pytest.raises(RuntimeError):
                run_episodes(
                    config=cfg,
                    guard=_mounted_guard(tmp_path),
                    clock=clock,
                    sleeper=sleeper,
                    heartbeats=hb,
                    faults=fc,
                    reset_ctrl=rc_ctrl,
                    safety=safety,
                    baseline_check=rc_ctrl.reset,
                )
            # Restart after kill: must stop any active fault and reset before continuing
            fc2 = FakeFaultControl(store, clock)
            rc2 = FakeResetControl(in_band=True)
            manifest = run_episodes(
                config=cfg,
                guard=_mounted_guard(tmp_path),
                clock=clock,
                sleeper=sleeper,
                heartbeats=hb,
                faults=fc2,
                reset_ctrl=rc2,
                safety=safety,
                baseline_check=rc2.reset,
            )
            assert fc2.stopped >= 1
            assert rc2.calls >= 1
            assert manifest.episodes[0].status == EpisodeStatus.COMPLETED
            manifest_path.unlink()

    def test_safety_abort_stops_fault_writes_abort_ts_and_does_not_rerun(
        self, tmp_path: Path
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock)
        fc = FakeFaultControl(store, clock)
        rc = FakeResetControl(in_band=True)
        safety = FakeSafetyMetrics(
            [(50.0, 10.0), (86.0, 10.0)]
        )  # disk > 85% on second poll

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.DISK_TEMP_FILES, 1),
        )
        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=rc,
            safety=safety,
            baseline_check=rc.reset,
        )
        assert len(manifest.episodes) == 1
        assert manifest.episodes[0].status == EpisodeStatus.ABORTED
        assert rc.calls >= 1
        run_id = store.list_runs()[0]
        label = store.load(run_id)
        assert "abort_ts" in label.params

    def test_stuck_dirty_baseline_skips_and_reruns_up_to_cap(
        self, tmp_path: Path
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock)
        hb.incident = "open"  # stuck dirty
        fc = FakeFaultControl(store, clock)
        rc = FakeResetControl(in_band=True)
        safety = FakeSafetyMetrics([(50.0, 10.0)])

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.CONFIG_ERROR, 1),
            baseline_timeout_s=30.0,
            poll_s=15.0,
        )
        # Circuit breaker stops after 3 consecutive skipped_dirty; resuming reaches max 8 attempts.
        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=rc,
            safety=safety,
            baseline_check=rc.reset,
        )
        assert len(manifest.episodes) == 3
        assert manifest.stop_reason is not None

        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=rc,
            safety=safety,
            baseline_check=rc.reset,
        )
        assert len(manifest.episodes) == 6
        assert manifest.stop_reason is not None

        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=rc,
            safety=safety,
            baseline_check=rc.reset,
        )
        # Initial attempt + reruns up to max 8 attempts total
        assert len(manifest.episodes) == 8
        assert all(ep.status == EpisodeStatus.SKIPPED_DIRTY for ep in manifest.episodes)
        assert len(fc.started) == 0

    def test_preflight_fails_when_no_heartbeat_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock, lines=[])
        fc = FakeFaultControl(store, clock)
        rc = FakeResetControl(in_band=True)
        safety = FakeSafetyMetrics([(50.0, 10.0)])

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.CONFIG_ERROR, 1),
        )
        with pytest.raises(HeartbeatPreflightError):
            run_episodes(
                config=cfg,
                guard=_mounted_guard(tmp_path),
                clock=clock,
                sleeper=sleeper,
                heartbeats=hb,
                faults=fc,
                reset_ctrl=rc,
                safety=safety,
                baseline_check=rc.reset,
            )
        out = capsys.readouterr().out
        assert "no fresh heartbeat from mendro-agent.service" in out
        assert "systemd-journal" in out
        assert len(fc.started) == 0

    def test_preflight_fails_when_heartbeat_is_stale(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(
            clock,
            lines=[HeartbeatLine(ts=10000.0 - 181.0, mode="model", incident="none")],
        )
        fc = FakeFaultControl(store, clock)
        rc = FakeResetControl(in_band=True)
        safety = FakeSafetyMetrics([(50.0, 10.0)])

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.CONFIG_ERROR, 1),
            staleness_s=180.0,
        )
        with pytest.raises(HeartbeatPreflightError):
            run_episodes(
                config=cfg,
                guard=_mounted_guard(tmp_path),
                clock=clock,
                sleeper=sleeper,
                heartbeats=hb,
                faults=fc,
                reset_ctrl=rc,
                safety=safety,
                baseline_check=rc.reset,
            )
        out = capsys.readouterr().out
        assert "no fresh heartbeat from mendro-agent.service" in out
        assert len(fc.started) == 0

    def test_main_exits_nonzero_on_preflight_and_circuit_breaker(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        import testbed.episodes as ep_mod

        monkeypatch.setattr(
            ep_mod, "load_settings", lambda: type("S", (), {"sandbox_root": tmp_path})()
        )
        monkeypatch.setattr(
            ep_mod, "guard_from_settings", lambda _: _mounted_guard(tmp_path)
        )
        monkeypatch.setattr(ep_mod, "build_real_adapters", lambda **_: object())
        monkeypatch.setattr(ep_mod, "RealResetRunner", lambda **_: FakeResetControl())
        monkeypatch.setattr(ep_mod, "_RealFaultControl", lambda **_: object())
        monkeypatch.setattr(ep_mod, "_RealSafetyMetrics", lambda *_: object())

        def fail_preflight(**_: Any) -> EpisodeManifest:
            print(
                "no fresh heartbeat from mendro-agent.service: "
                "is the agent running, and is this user in the systemd-journal group?"
            )
            raise HeartbeatPreflightError("no fresh heartbeat")

        monkeypatch.setattr(ep_mod, "run_episodes", fail_preflight)
        rc = main(["--manifest", str(tmp_path / "m.json")])
        assert rc != 0
        assert "no fresh heartbeat from mendro-agent.service" in capsys.readouterr().out

        monkeypatch.setattr(
            ep_mod,
            "run_episodes",
            lambda **_: EpisodeManifest(
                seed=42,
                episodes=(),
                stop_reason="circuit_breaker: 3 consecutive skipped_dirty",
            ),
        )
        rc2 = main(["--manifest", str(tmp_path / "m.json")])
        assert rc2 != 0

    def test_circuit_breaker_stops_after_three_consecutive_skipped_dirty(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock)
        hb.incident = "open"
        fc = FakeFaultControl(store, clock)
        rc = FakeResetControl(in_band=True)
        safety = FakeSafetyMetrics([(50.0, 10.0)])

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.CONFIG_ERROR, 5),
            baseline_timeout_s=30.0,
            poll_s=15.0,
        )
        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=rc,
            safety=safety,
            baseline_check=rc.reset,
        )
        assert len(manifest.episodes) == 5
        assert [ep.status for ep in manifest.episodes[:3]] == [
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.SKIPPED_DIRTY,
        ]
        assert [ep.status for ep in manifest.episodes[3:]] == [
            EpisodeStatus.PENDING,
            EpisodeStatus.PENDING,
        ]
        assert manifest.stop_reason is not None
        assert "3" in manifest.stop_reason
        assert "skipped_dirty" in manifest.stop_reason
        assert "baseline stayed dirty" in manifest.stop_reason
        loaded = EpisodeManifest.load(manifest_path)
        assert loaded.stop_reason == manifest.stop_reason
        out = capsys.readouterr().out
        assert "baseline stayed dirty" in out
        assert "no fresh heartbeat from mendro-agent.service" not in out
        assert len(fc.started) == 0

    def test_circuit_breaker_resets_count_on_normal_episode(
        self, tmp_path: Path
    ) -> None:
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        manifest_path = tmp_path / "episodes" / "manifest.json"
        manifest_path.parent.mkdir()
        clock = FakeClock(start=10000.0)
        sleeper = FakeSleeper(clock)
        store = LabelStore(labels_dir, clock)
        hb = FakeHeartbeatSource(clock)
        fc = FakeFaultControl(store, clock)

        # 2 dirty, 1 clean (resets count), 2 dirty, 1 clean -> never reaches 3 consecutive
        # Note: dirty episodes are rerun at the end, so make reruns clean too.
        episode_clean = [False, False, True, False, False, True, True, True, True, True]
        reset_ctrl = FakeResetControl(in_band=True)
        call_idx = {"n": 0}

        def single_shot_baseline() -> BaselineCheckResult:
            ok = episode_clean[min(call_idx["n"], len(episode_clean) - 1)]
            call_idx["n"] += 1
            return BaselineCheckResult(
                cpu=MetricCheckResult("cpu_pct", 25.0, 20.0, 32.0, ok),
                ram=MetricCheckResult("ram_pct", 10.0, 1.0, 60.0, True),
                disk=MetricCheckResult("disk_pct", 50.0, 40.0, 60.0, True),
                attempts=1,
            )

        cfg = EpisodeDriverConfig(
            manifest_path=manifest_path,
            seed=1,
            only=(FaultType.CONFIG_ERROR, 6),
            baseline_timeout_s=0.0,
            poll_s=15.0,
        )
        manifest = run_episodes(
            config=cfg,
            guard=_mounted_guard(tmp_path),
            clock=clock,
            sleeper=sleeper,
            heartbeats=hb,
            faults=fc,
            reset_ctrl=reset_ctrl,
            safety=FakeSafetyMetrics([(50.0, 10.0)]),
            baseline_check=single_shot_baseline,
        )
        assert manifest.stop_reason is None
        assert [ep.status for ep in manifest.episodes[:6]] == [
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.COMPLETED,
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.SKIPPED_DIRTY,
            EpisodeStatus.COMPLETED,
        ]
        assert len(manifest.episodes) == 8
        assert all(ep.status == EpisodeStatus.COMPLETED for ep in manifest.episodes[6:])

    def test_journalctl_distinguishes_failure_from_empty_output(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        import subprocess

        import testbed.episodes as ep_mod

        class FakeProc:
            def __init__(self, returncode: int, stdout: str, stderr: str) -> None:
                self.returncode = returncode
                self.stdout = stdout
                self.stderr = stderr

        src = JournalctlHeartbeatSource()

        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, **kw: FakeProc(
                1, "", "Insufficient permissions to access the system journal."
            ),
        )
        with caplog.at_level("WARNING", logger=ep_mod.__name__):
            lines = src.read_recent()
        assert lines == []
        assert any("journalctl failed" in rec.message for rec in caplog.records)

        caplog.clear()
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, **kw: FakeProc(0, "Started mendro-agent.service.\n", ""),
        )
        with caplog.at_level("WARNING", logger=ep_mod.__name__):
            lines = src.read_recent()
        assert lines == []
        assert any("no heartbeat lines yet" in rec.message for rec in caplog.records)

    def test_manifest_never_half_written_on_replace_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text('{"seed": 1, "episodes": []}\n', encoding="utf-8")

        def fail_replace(src: Any, dst: Any) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(os, "replace", fail_replace)
        with pytest.raises(OSError, match="disk full"):
            EpisodeManifest(seed=2, episodes=()).save_atomic(manifest_path)

        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert data["seed"] == 1
        assert [p.name for p in tmp_path.iterdir()] == ["manifest.json"]
        assert FAULT_CAPS_S[FaultType.DISK_TEMP_FILES] == 2400.0
        assert FAULT_CAPS_S[FaultType.DISK_LOGS] == 2700.0
        assert FAULT_CAPS_S[FaultType.MEMORY_LEAK] == 1800.0
        assert FAULT_CAPS_S[FaultType.SERVICE_DOWN] == 900.0
        assert FAULT_CAPS_S[FaultType.CONFIG_ERROR] == 900.0
