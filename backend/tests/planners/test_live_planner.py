from __future__ import annotations

import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk
from mendro.planners.live import (
    LiveMetricsSampler,
    LivePlanResult,
    build_live_evidence,
    run_live_plan,
)
from mendro.planners.llm_flags import LLMFlagProvider


def _policy() -> Policy:
    return Policy(
        version=1,
        sandbox_root="/sandbox",
        protected_targets=[],
        actions={
            Operation.CLEAR_TEMP: ActionSpec(
                operation=Operation.CLEAR_TEMP,
                allowed_faults=[FaultType.DISK_TEMP_FILES],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/tmp"],
                recovery_step="restore_from_quarantine",
                recovery_precondition="quarantine_writable",
            ),
            Operation.ROTATE_LOGS: ActionSpec(
                operation=Operation.ROTATE_LOGS,
                allowed_faults=[FaultType.DISK_LOGS],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/logs"],
                recovery_step="restore_from_archive",
                recovery_precondition="archive_space_free",
            ),
            Operation.RESTART_APPLICATION: ActionSpec(
                operation=Operation.RESTART_APPLICATION,
                allowed_faults=[FaultType.MEMORY_LEAK],
                base_risk=Risk.MEDIUM,
                scope_roots=["shopapp.service"],
                recovery_step="restart_previous_state",
                recovery_precondition="unit_known",
            ),
            Operation.RESTART_SERVICE: ActionSpec(
                operation=Operation.RESTART_SERVICE,
                allowed_faults=[FaultType.SERVICE_DOWN],
                base_risk=Risk.MEDIUM,
                scope_roots=["postgresql.service"],
                recovery_step="restart_again_or_report",
                recovery_precondition="unit_known",
            ),
            Operation.ROLLBACK_CONFIG: ActionSpec(
                operation=Operation.ROLLBACK_CONFIG,
                allowed_faults=[FaultType.CONFIG_ERROR],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/config"],
                recovery_step="restore_current_copy",
                recovery_precondition="previous_version_checksum_ok",
            ),
        },
        thresholds={
            "cpu_pct": 90.0,
            "ram_pct": 90.0,
            "disk_pct": 90.0,
            "disk_growth_pct_per_min": 2.0,
        },
    )


class _FakeTransport:
    def __init__(self) -> None:
        self.called = 0

    def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
        self.called += 1
        return type(
            "R",
            (),
            {
                "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                "model_name": model_tag,
                "model_digest": "sha256:test",
            },
        )()


class _FakeProbe:
    def free_ram_mb(self) -> float:
        return 9999.0

    def free_disk_mb(self) -> float:
        return 9999.0


class _BlockedProbe:
    def free_ram_mb(self) -> float:
        return 0.0

    def free_disk_mb(self) -> float:
        return 0.0


def test_run_live_plan_returns_plan_and_tracker_states() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 3.0,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 100,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": 50,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {
                "shopapp.service": {
                    "name": "shopapp.service",
                    "main_pid": 123,
                    "ram_pct": 10.0,
                    "control_group": "/system.slice/shopapp.service",
                },
            },
        }
    )
    llm_flags = LLMFlagProvider()
    transport = _FakeTransport()

    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=evidence,
        policy=_policy(),
        llm_flags=llm_flags,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=transport,
        resource_probe=_FakeProbe(),
    )

    assert isinstance(result, LivePlanResult)
    assert result.fault_type == FaultType.DISK_TEMP_FILES
    assert result.plan is not None
    assert result.plan.operation == Operation.CLEAR_TEMP
    assert result.llm_running is False
    assert result.evidence_source == "linux_fresh_read"
    assert "folder_growth_bytes_per_min" in result.tracker_states
    assert "/sandbox/app/tmp" in result.tracker_states["folder_growth_bytes_per_min"]
    assert "process_ram_rise_pct" in result.tracker_states
    assert result.errors == []
    # rule table matched first; LLM not needed
    assert transport.called == 0
    assert result.plan_source == "rule"
    assert result.model_name is None
    assert result.model_digest is None
    proc = result.evidence_summary["processes"]["shopapp.service"]
    assert proc["main_pid"] == 123
    assert proc["control_group"] == "/system.slice/shopapp.service"


def test_run_live_plan_returns_no_plan_when_no_match() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {"metrics": {"timestamp": 0.0, "cpu_pct": 1.0, "ram_pct": 1.0, "disk_pct": 10.0}}
    )
    llm_flags = LLMFlagProvider()

    result = run_live_plan(
        fault_type=FaultType.UNKNOWN,
        evidence=evidence,
        policy=_policy(),
        llm_flags=llm_flags,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=_BlockedProbe(),
    )

    assert result.plan is None
    assert result.fault_type == FaultType.UNKNOWN


def test_build_live_evidence_scopes_to_policy_filesystem_roots() -> None:
    policy = _policy()
    evidence = build_live_evidence(policy, clock=FakeClock(0.0))
    assert [str(p) for p in evidence._scope_roots] == [
        str(__import__("pathlib").Path(p).resolve(strict=False))
        for p in ["/sandbox/app/tmp", "/sandbox/app/logs", "/sandbox/app/config"]
    ]


def test_run_live_plan_reads_fresh_evidence_without_collector() -> None:
    """No collector/store dependency: evidence is read fresh via EvidenceSource."""
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 1.0,
                "ram_pct": 1.0,
                "disk_pct": 95.0,
                "disk_growth_pct_per_min": 5.0,
                "net_kbps": 0.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {"shopapp.service": {"name": "shopapp.service", "ram_pct": 1.0}},
        }
    )
    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=evidence,
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=_FakeProbe(),
    )
    assert result.evidence_source == "linux_fresh_read"
    # evidence summary came from the passed evidence object (fresh read), not collector
    assert result.evidence_summary["metrics"]["disk_pct"] == 95.0


def test_run_live_plan_warmup_samples_feed_trackers_and_compute_growth() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    # evidence changes over warmup samples (growing temp dir)
    sizes = iter([100, 160, 220])

    class _GrowingEvidence:
        def metrics(self):  # type: ignore[no-untyped-def]
            return FakeEvidence(
                {
                    "metrics": {
                        "timestamp": clock.now(),
                        "cpu_pct": 1.0,
                        "ram_pct": 20.0,
                        "disk_pct": 95.0,
                        "disk_growth_pct_per_min": 0.0,
                        "net_kbps": 0.0,
                        "during_incident": True,
                        "llm_running": False,
                    }
                }
            ).metrics()

        def path_info(self, path: str):  # type: ignore[no-untyped-def]
            if path == "/sandbox/app/tmp":
                return {"path": path, "size_bytes": next(sizes), "exists": True, "is_dir": True}
            return {"path": path, "size_bytes": 50, "exists": True, "is_dir": True}

        def process_info(self, name: str):  # type: ignore[no-untyped-def]
            return {"name": name, "ram_pct": 10.0}

    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock.advance(seconds)

    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=_GrowingEvidence(),  # type: ignore[arg-type]
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=_FakeProbe(),
        warmup_samples=2,
        warmup_interval_s=30.0,
        sleep_fn=fake_sleep,
    )

    assert sleeps == [30.0]  # one interval between two samples
    growth = result.tracker_states["folder_growth_bytes_per_min"]["/sandbox/app/tmp"]
    assert growth != "unknown"
    assert growth > 0


def test_live_metrics_sampler_uses_reader_and_rate_calculators() -> None:
    from mendro.collector.fakes import FakeReader, make_reading

    clock = FakeClock(100.0)
    readings = [
        make_reading(cpu_pct=10.0, ram_pct=20.0, disk_pct=50.0, net_bytes_total=1000),
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=52.0, net_bytes_total=2000),
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=54.0, net_bytes_total=3000),
    ]
    reader = FakeReader(readings)
    sampler = LiveMetricsSampler(
        reader=reader,
        clock=clock,
        growth_window_s=120.0,
    )

    sampler.prime()  # primes reader + seeds baseline (no Sample)
    clock.advance(30.0)
    sampler.sample()
    clock.advance(30.0)
    s2 = sampler.sample()

    assert s2.cpu_pct == 30.0
    assert s2.ram_pct == 40.0
    assert s2.disk_pct == 54.0
    assert s2.net_kbps > 0.0  # computed from counter delta, not invented
    assert s2.disk_growth_pct_per_min > 0.0  # computed from disk growth, not invented
    assert s2.during_incident is False
    assert s2.llm_running is False
    assert sampler.latest().timestamp == s2.timestamp


def test_live_metrics_sampler_growth_absent_after_prime_plus_one_reading() -> None:
    from mendro.collector.fakes import FakeReader, make_reading

    clock = FakeClock(100.0)
    readings = [
        make_reading(cpu_pct=10.0, ram_pct=20.0, disk_pct=50.0, net_bytes_total=1000),  # prime
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=52.0, net_bytes_total=2000),  # first
    ]
    reader = FakeReader(readings)
    sampler = LiveMetricsSampler(reader=reader, clock=clock, growth_window_s=120.0)

    sampler.prime()
    clock.advance(30.0)
    sampler.sample()

    assert sampler.growth_pct_per_min() is None


def test_run_live_plan_warmup_samples_metrics_sampler_no_invented_values() -> None:
    from mendro.collector.fakes import FakeReader, make_reading

    clock = FakeClock(100.0)
    readings = [
        make_reading(cpu_pct=10.0, ram_pct=20.0, disk_pct=50.0, net_bytes_total=1000),  # prime seed
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=52.0, net_bytes_total=2000),  # sample 1
        make_reading(cpu_pct=35.0, ram_pct=45.0, disk_pct=55.0, net_bytes_total=4000),  # sample 2
    ]
    reader = FakeReader(readings)
    sampler = LiveMetricsSampler(reader=reader, clock=clock, growth_window_s=120.0)

    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {"shopapp.service": {"name": "shopapp.service", "ram_pct": 1.0}},
        }
    )

    # evidence.metrics() will be provided by sampler via wrapper
    class _EvidenceWithMetrics:
        def metrics(self):  # type: ignore[no-untyped-def]
            return sampler.latest()

        def path_info(self, path: str):  # type: ignore[no-untyped-def]
            return evidence.path_info(path)

        def process_info(self, name: str):  # type: ignore[no-untyped-def]
            return evidence.process_info(name)

    sleeps: list[float] = []

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock.advance(seconds)

    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=_EvidenceWithMetrics(),  # type: ignore[arg-type]
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=_FakeProbe(),
        warmup_samples=2,
        warmup_interval_s=30.0,
        sleep_fn=fake_sleep,
        metrics_sampler=sampler,
    )

    assert sleeps == [30.0, 30.0]  # initial delta + interval
    metrics = result.evidence_summary["metrics"]
    assert metrics["cpu_pct"] == 35.0
    assert metrics["ram_pct"] == 45.0
    assert metrics["disk_pct"] == 55.0
    assert metrics["net_kbps"] > 0.0
    # growth computed from real samples, not invented zero
    assert metrics["disk_growth_pct_per_min"] > 0.0


def test_run_live_plan_falls_back_to_llm_when_rule_table_misses() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    # disk/temp evidence does NOT match rule table (disk low, no growth)
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 1.0,
                "ram_pct": 1.0,
                "disk_pct": 10.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 0.0,
                "during_incident": False,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {"shopapp.service": {"name": "shopapp.service", "ram_pct": 1.0}},
        }
    )
    llm_flags = LLMFlagProvider()
    seen: dict[str, object] = {}

    class _LLMTransport:
        def generate(self, *, prompt, json_schema, model_tag, max_tokens, keep_alive):  # type: ignore[no-untyped-def]
            seen["llm_running_during_generate"] = llm_flags.llm_running()
            seen["model_tag"] = model_tag
            return type(
                "R",
                (),
                {
                    "raw_text": '{"operation":"clear_temp","target":"/sandbox/app/tmp"}',
                    "model_name": "qwen3:1.7b",
                    "model_digest": "sha256:testdigest",
                },
            )()

    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=evidence,
        policy=_policy(),
        llm_flags=llm_flags,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_LLMTransport(),
        resource_probe=_FakeProbe(),  # gate passes
    )

    assert result.plan is not None
    assert result.plan.operation == Operation.CLEAR_TEMP
    assert str(result.plan.source) == "llm" or result.plan.source.value == "llm"
    assert seen["llm_running_during_generate"] is True
    assert llm_flags.llm_running() is False  # cleared after
    assert result.plan_source == "llm"
    assert result.model_name == "qwen3:1.7b"
    assert result.model_digest == "sha256:testdigest"


def test_system_resource_probe_uses_mem_available(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from mendro.planners.live import SystemResourceProbe

    meminfo = tmp_path / "meminfo"
    meminfo.write_text(
        "MemTotal:       1000000 kB\nMemFree:         100000 kB\nMemAvailable:    400000 kB\n"
    )
    probe = SystemResourceProbe(meminfo_path=meminfo, disk_path=tmp_path)
    assert probe.free_ram_mb() == (400000 / 1024)


def test_run_live_plan_captures_planner_error_and_returns_result() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 10.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 1.0,
                "during_incident": False,
                "llm_running": False,
            }
        }
    )
    llm_flags = LLMFlagProvider()

    class _BoomTransport:
        def generate(self, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    result = run_live_plan(
        fault_type=FaultType.UNKNOWN,
        evidence=evidence,
        policy=_policy(),
        llm_flags=llm_flags,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        transport=_BoomTransport(),
        resource_probe=_FakeProbe(),
    )

    assert result.plan is None
    assert result.errors
    assert any("boom" in e for e in result.errors)


def test_run_live_plan_resource_probe_free_disk_stays_on_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import mendro.planners.live as live_mod

    captured: dict[str, object] = {}

    class _CaptureProbe:
        def __init__(self, *args: object, **kwargs: object) -> None:
            captured["args"] = args
            captured["kwargs"] = dict(kwargs)

        def free_ram_mb(self) -> float:
            return 9999.0

        def free_disk_mb(self) -> float:
            return 9999.0

    monkeypatch.setattr(live_mod, "SystemResourceProbe", _CaptureProbe)
    clock = FakeClock(0.0)
    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 0.0,
                "cpu_pct": 1.0,
                "ram_pct": 1.0,
                "disk_pct": 10.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 0.0,
                "during_incident": False,
                "llm_running": False,
            }
        }
    )
    run_live_plan(
        fault_type=FaultType.UNKNOWN,
        evidence=evidence,
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
        folder_tracker=FolderGrowthTracker(clock=clock),
        process_tracker=ProcessMemoryTracker(clock=clock),
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=None,
    )
    assert captured["args"] == ()
    kwargs = captured["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs.get("disk_path", "/") == "/"


def test_system_resource_probe_free_disk_defaults_to_root() -> None:
    from pathlib import Path

    from mendro.planners.live import SystemResourceProbe

    probe = SystemResourceProbe()
    assert probe._disk_path == Path("/")


def test_live_metrics_sampler_growth_absent_when_long_interval_evicts_points() -> None:
    from mendro.collector.fakes import FakeReader, make_reading

    clock = FakeClock(0.0)
    readings = [
        make_reading(cpu_pct=10.0, ram_pct=20.0, disk_pct=50.0, net_bytes_total=1000),
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=52.0, net_bytes_total=2000),
        make_reading(cpu_pct=35.0, ram_pct=45.0, disk_pct=55.0, net_bytes_total=3000),
    ]
    sampler = LiveMetricsSampler(reader=FakeReader(readings), clock=clock, growth_window_s=120.0)
    sampler.prime()
    clock.advance(75.0)
    sampler.sample()
    clock.advance(75.0)
    sampler.sample()
    # window 120s < interval 75s: the prime seed is evicted; no real 3-point slope
    assert sampler.growth_pct_per_min() is None


def test_run_live_plan_long_interval_evidence_summary_disk_growth_null() -> None:
    from mendro.collector.fakes import FakeReader, make_reading

    clock = FakeClock(0.0)
    readings = [
        make_reading(cpu_pct=10.0, ram_pct=20.0, disk_pct=50.0, net_bytes_total=1000),
        make_reading(cpu_pct=30.0, ram_pct=40.0, disk_pct=52.0, net_bytes_total=2000),
        make_reading(cpu_pct=35.0, ram_pct=45.0, disk_pct=55.0, net_bytes_total=3000),
    ]
    sampler = LiveMetricsSampler(reader=FakeReader(readings), clock=clock, growth_window_s=120.0)
    base = FakeEvidence(
        {
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": 1,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {"shopapp.service": {"name": "shopapp.service", "ram_pct": 1.0}},
        }
    )

    class _EvidenceWithMetrics:
        def metrics(self):  # type: ignore[no-untyped-def]
            return sampler.latest()

        def path_info(self, path: str):  # type: ignore[no-untyped-def]
            return base.path_info(path)

        def process_info(self, name: str):  # type: ignore[no-untyped-def]
            return base.process_info(name)

    def fake_sleep(seconds: float) -> None:
        clock.advance(seconds)

    result = run_live_plan(
        fault_type=FaultType.DISK_TEMP_FILES,
        evidence=_EvidenceWithMetrics(),  # type: ignore[arg-type]
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
        folder_tracker=FolderGrowthTracker(clock=clock),
        process_tracker=ProcessMemoryTracker(clock=clock),
        clock=clock,
        transport=_FakeTransport(),
        resource_probe=_FakeProbe(),
        warmup_samples=2,
        warmup_interval_s=75.0,
        sleep_fn=fake_sleep,
        metrics_sampler=sampler,
    )
    assert result.evidence_summary["metrics"]["disk_growth_pct_per_min"] is None
