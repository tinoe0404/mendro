from __future__ import annotations

import logging

import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.live_feed import LiveTrackerFeed, scope_roots_for_operations
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk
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
        thresholds={},
    )


def _evidence(tmp_size: int = 100, log_size: int = 200, ram_pct: float = 10.0) -> FakeEvidence:
    return FakeEvidence(
        {
            "paths": {
                "/sandbox/app/tmp": {
                    "path": "/sandbox/app/tmp",
                    "size_bytes": tmp_size,
                    "exists": True,
                    "is_dir": True,
                },
                "/sandbox/app/logs": {
                    "path": "/sandbox/app/logs",
                    "size_bytes": log_size,
                    "exists": True,
                    "is_dir": True,
                },
            },
            "processes": {
                "shopapp.service": {"name": "shopapp.service", "ram_pct": ram_pct},
            },
        }
    )


def test_feed_samples_policy_scope_roots_only() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    llm_flags = LLMFlagProvider()
    feed = LiveTrackerFeed(
        evidence=_evidence(),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=llm_flags,
    )

    clock.set(0.0)
    feed.sample_once()
    clock.set(60.0)
    feed.sample_once()

    # watched: disk action scope roots + restart_application scope root
    assert folder.growth_bytes_per_min("/sandbox/app/tmp") != "unknown"
    assert folder.growth_bytes_per_min("/sandbox/app/logs") != "unknown"
    assert process.ram_rise_pct("shopapp.service") != "unknown"

    # not watched: restart_service / rollback_config scope roots
    assert folder.growth_bytes_per_min("/sandbox/app/config") == "unknown"
    assert process.ram_rise_pct("postgresql.service") == "unknown"


def test_feed_skips_when_llm_running() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    llm_flags = LLMFlagProvider()
    llm_flags.set_running(True)
    feed = LiveTrackerFeed(
        evidence=_evidence(tmp_size=100, log_size=200, ram_pct=10.0),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=llm_flags,
    )

    clock.set(0.0)
    feed.sample_once()
    clock.set(60.0)
    feed.sample_once()

    assert folder.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"
    assert folder.growth_bytes_per_min("/sandbox/app/logs") == "unknown"
    assert process.ram_rise_pct("shopapp.service") == "unknown"
    assert feed.sample_failures == 0


def test_one_llm_flag_drives_feed_and_shared_flag_state() -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    llm_flags = LLMFlagProvider()
    feed = LiveTrackerFeed(
        evidence=_evidence(),
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=llm_flags,
    )

    # flag off -> feed samples
    clock.set(0.0)
    feed.sample_once()
    clock.set(60.0)
    feed.sample_once()
    assert folder.growth_bytes_per_min("/sandbox/app/tmp") != "unknown"

    # same flag on -> feed skips (no new samples recorded)
    before = folder.growth_bytes_per_min("/sandbox/app/tmp")
    llm_flags.set_running(True)
    clock.set(120.0)
    feed.sample_once()
    assert llm_flags.llm_running() is True
    assert folder.growth_bytes_per_min("/sandbox/app/tmp") == before
    assert feed.sample_failures == 0


def test_feed_counts_failures_and_logs_without_raising(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    # evidence missing paths/processes -> sample_from_evidence returns None
    evidence = FakeEvidence({"paths": {}, "processes": {}})
    feed = LiveTrackerFeed(
        evidence=evidence,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
    )

    with caplog.at_level(logging.WARNING):
        feed.sample_once()  # must not raise

    # 2 folder targets + 1 process target = 3 failures
    assert feed.sample_failures == 3
    assert "unavailable" in caplog.text.lower() or "failed" in caplog.text.lower()
    # no fabricated rates
    assert folder.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"
    assert folder.growth_bytes_per_min("/sandbox/app/logs") == "unknown"
    assert process.ram_rise_pct("shopapp.service") == "unknown"


def test_feed_does_not_crash_on_unexpected_exception(caplog: pytest.LogCaptureFixture) -> None:
    class BoomEvidence:
        def path_info(self, path: str):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

        def process_info(self, name: str):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    feed = LiveTrackerFeed(
        evidence=BoomEvidence(),  # type: ignore[arg-type]
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
    )

    with caplog.at_level(logging.WARNING):
        feed.sample_once()  # must not raise

    assert feed.sample_failures == 3
    assert folder.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"
    assert process.ram_rise_pct("shopapp.service") == "unknown"


def test_scope_roots_for_operations_is_public_helper() -> None:
    roots = scope_roots_for_operations(_policy(), (Operation.CLEAR_TEMP, Operation.ROTATE_LOGS))
    assert roots == ("/sandbox/app/tmp", "/sandbox/app/logs")


def test_feed_rate_limits_repeated_failure_logs(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock(0.0)
    folder = FolderGrowthTracker(clock=clock)
    process = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence({"paths": {}, "processes": {}})
    feed = LiveTrackerFeed(
        evidence=evidence,
        folder_tracker=folder,
        process_tracker=process,
        clock=clock,
        policy=_policy(),
        llm_flags=LLMFlagProvider(),
    )

    with caplog.at_level(logging.WARNING):
        for _ in range(5):
            feed.sample_once()

    # 3 targets * 5 calls = 15 failures counted
    assert feed.sample_failures == 15
    # but warnings are rate-limited (not 15 identical warning lines)
    warning_records = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warning_records) < 15
