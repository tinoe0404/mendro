"""Tests for main application composition root and build_collector_service."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

import pytest

from mendro.collector.fakes import FakeFlags, make_sample
from mendro.collector.fanout import FanOutExporter
from mendro.collector.otel import OtelSampleExporter
from mendro.collector.ports import ExportError
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.flags import DetectorFlags
from mendro.detector.service import DetectorService
from mendro.detector.step import DetectionStep
from mendro.evidence.linux import LinuxEvidenceSource
from mendro.main import (
    CompositeFlagProvider,
    Pipeline,
    build_collector_service,
    build_pipeline,
    build_tracker_feed,
    thresholds_from_policy,
)
from mendro.matcher.live_feed import LiveTrackerFeed
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, Policy
from mendro.models.enums import FaultType, Operation, Risk
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.storage.sample_repository import SqliteSampleRepository, StorageError


def test_build_collector_service_otel_disabled(tmp_path: Path) -> None:
    """Otel exporter is None when otel_enabled is False."""
    db_file = tmp_path / "test_no_otel.db"
    settings = CollectorSettings(
        otel_enabled=False,
        db_path=str(db_file),
    )
    with contextlib.ExitStack() as stack:
        svc = build_collector_service(settings, stack)
        assert isinstance(svc, CollectorService)
        assert svc._exporter is None
        assert isinstance(svc._store, SqliteSampleRepository)
        assert svc._pruner is not None
        assert not svc._started


def test_build_collector_service_otel_enabled(tmp_path: Path) -> None:
    """Otel exporter is wired when otel_enabled is True."""
    db_file = tmp_path / "test_otel.db"
    settings = CollectorSettings(
        otel_enabled=True,
        db_path=str(db_file),
    )
    with contextlib.ExitStack() as stack:
        svc = build_collector_service(settings, stack)
        assert isinstance(svc, CollectorService)
        assert isinstance(svc._exporter, OtelSampleExporter)
        assert not svc._started


def test_exit_stack_closes_resources(tmp_path: Path) -> None:
    """ExitStack cleanup closes both SqliteSampleRepository and OtelSampleExporter."""
    db_file = tmp_path / "test_cleanup.db"
    settings = CollectorSettings(
        otel_enabled=True,
        db_path=str(db_file),
    )
    stack = contextlib.ExitStack()
    svc = build_collector_service(settings, stack)
    repo = svc._store
    exporter = svc._exporter
    assert isinstance(repo, SqliteSampleRepository)
    assert isinstance(exporter, OtelSampleExporter)

    # Before close, store works
    sample = make_sample()
    repo.add(sample)
    exporter.export(sample)

    # Close stack
    stack.close()

    # After close, operations raise their respective errors
    with pytest.raises(StorageError):
        repo.add(sample)

    with pytest.raises(ExportError):
        exporter.export(sample)


def test_config_warnings_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Config warnings are logged at WARNING level."""
    # db_path inside disk_path triggers a config warning
    disk_dir = tmp_path / "disk"
    disk_dir.mkdir()
    db_file = disk_dir / "db.sqlite"

    settings = CollectorSettings(
        disk_path=str(disk_dir),
        db_path=str(db_file),
        otel_enabled=False,
    )

    with (
        caplog.at_level(logging.WARNING, logger="mendro.main"),
        contextlib.ExitStack() as stack,
    ):
        build_collector_service(settings, stack)

    warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warning_records) >= 1
    assert any("db_path is located under disk_path" in r.message for r in warning_records)


def test_custom_clock_and_flags_injected(tmp_path: Path) -> None:
    """Custom Clock and FlagProvider instances are wired to the service."""
    db_file = tmp_path / "test_custom.db"
    settings = CollectorSettings(
        otel_enabled=False,
        db_path=str(db_file),
    )
    clock = FakeClock(5000.0)
    flags = FakeFlags(incident=True, llm=True)

    with contextlib.ExitStack() as stack:
        svc = build_collector_service(settings, stack, clock=clock, flags=flags)
        assert svc._clock is clock
        assert svc._collector._flags is flags


# ---------------------------------------------------------------------------
# Pipeline Tests
# ---------------------------------------------------------------------------

_TEST_THRESHOLDS: dict[str, float] = {
    "cpu_pct": 90.0,
    "ram_pct": 90.0,
    "disk_pct": 90.0,
    "disk_growth_pct_per_min": 1.0,
}


def test_build_pipeline_returns_pipeline_and_nothing_running(tmp_path: Path) -> None:
    """build_pipeline returns Pipeline with expected types and starts no threads."""
    import threading

    threads_before = threading.active_count()

    db_file = tmp_path / "test_pipeline.db"
    collector_settings = CollectorSettings(otel_enabled=False, db_path=str(db_file))
    detector_settings = DetectorSettings()

    with contextlib.ExitStack() as stack:
        pipeline = build_pipeline(
            collector_settings=collector_settings,
            detector_settings=detector_settings,
            thresholds=_TEST_THRESHOLDS,
            stack=stack,
        )

        assert isinstance(pipeline, Pipeline)
        assert isinstance(pipeline.collector_service, CollectorService)
        assert isinstance(pipeline.detector_service, DetectorService)
        assert isinstance(pipeline.detector, Detector)

        # Retrainer uses real SQLite repository as training source
        assert isinstance(pipeline.detector_service._retrainer._source, SqliteSampleRepository)

        # Nothing is running
        assert not pipeline.collector_service._started
        assert not pipeline.detector_service.running
        assert threading.active_count() == threads_before


def test_build_pipeline_exporter_composition(tmp_path: Path) -> None:
    """Fan-out has DetectionStep only or otel + detection."""
    db_file = tmp_path / "test_exp.db"
    detector_settings = DetectorSettings()

    # 1. OTel disabled
    with contextlib.ExitStack() as stack:
        col_no_otel = CollectorSettings(otel_enabled=False, db_path=str(db_file))
        p1 = build_pipeline(col_no_otel, detector_settings, _TEST_THRESHOLDS, stack)
        exporter = p1.collector_service._exporter
        assert isinstance(exporter, FanOutExporter)
        assert len(exporter.exporters) == 1
        assert isinstance(exporter.exporters[0], DetectionStep)

    # 2. OTel enabled
    with contextlib.ExitStack() as stack:
        col_otel = CollectorSettings(otel_enabled=True, db_path=str(db_file))
        p2 = build_pipeline(col_otel, detector_settings, _TEST_THRESHOLDS, stack)
        exporter2 = p2.collector_service._exporter
        assert isinstance(exporter2, FanOutExporter)
        assert len(exporter2.exporters) == 2
        assert isinstance(exporter2.exporters[0], OtelSampleExporter)
        assert isinstance(exporter2.exporters[1], DetectionStep)


def test_build_pipeline_flags_wired(tmp_path: Path) -> None:
    """The collector's flags are the DetectorFlags of the pipeline's detector."""
    db_file = tmp_path / "test_flags.db"
    col_settings = CollectorSettings(otel_enabled=False, db_path=str(db_file))
    det_settings = DetectorSettings(persistence_m=1, persistence_n=1)

    with contextlib.ExitStack() as stack:
        pipeline = build_pipeline(col_settings, det_settings, _TEST_THRESHOLDS, stack)

        collector = pipeline.collector_service._collector
        detector = pipeline.detector
        flags = collector._flags

        assert isinstance(flags, DetectorFlags)
        assert flags._detector is detector

        # Initially no incident
        assert not flags.during_incident()

        # Breach fixed limit through detector -> during_incident becomes True
        detector.observe(make_sample(timestamp=100.0, cpu_pct=95.0))
        assert flags.during_incident()


def test_build_pipeline_stack_closes_resources(tmp_path: Path) -> None:
    """ExitStack cleanup closes repository and exporters."""
    db_file = tmp_path / "test_pipe_close.db"
    col_settings = CollectorSettings(otel_enabled=True, db_path=str(db_file))
    det_settings = DetectorSettings()

    stack = contextlib.ExitStack()
    pipeline = build_pipeline(col_settings, det_settings, _TEST_THRESHOLDS, stack)
    repo = pipeline.collector_service._store
    assert isinstance(repo, SqliteSampleRepository)

    # Store works before close
    sample = make_sample(timestamp=100.0)
    repo.add(sample)

    # Close stack
    stack.close()

    # Operations fail after close
    with pytest.raises(StorageError):
        repo.add(sample)


def test_build_pipeline_logs_warnings_from_both_settings(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Config warnings from both collector and detector settings are logged at WARNING."""
    disk_dir = tmp_path / "disk"
    disk_dir.mkdir()
    db_file = disk_dir / "db.sqlite"

    # db_path under disk_path triggers collector warning
    col_settings = CollectorSettings(disk_path=str(disk_dir), db_path=str(db_file))
    # max_gap_s <= interval_s triggers detector warning
    det_settings = DetectorSettings(max_gap_s=2.0)

    with (
        caplog.at_level(logging.WARNING, logger="mendro.main"),
        contextlib.ExitStack() as stack,
    ):
        build_pipeline(col_settings, det_settings, _TEST_THRESHOLDS, stack)

    records = [
        r for r in caplog.records if r.name == "mendro.main" and r.levelno == logging.WARNING
    ]
    messages = [r.getMessage() for r in records]

    assert any("db_path is located under disk_path" in msg for msg in messages)
    assert any(
        "max_gap_s (2.0s) is shorter than or equal to sample_interval_s (5.0s)" in msg
        for msg in messages
    )


def test_thresholds_from_policy() -> None:
    """thresholds_from_policy extracts the policy thresholds dictionary."""
    policy = Policy(
        version=1,
        protected_targets=[],
        actions={},
        thresholds=_TEST_THRESHOLDS,
    )
    assert thresholds_from_policy(policy) == _TEST_THRESHOLDS


def test_composite_flag_provider_combines_incident_and_llm() -> None:
    """CompositeFlagProvider delegates during_incident and llm_running independently."""
    from mendro.collector.fakes import FakeFlags
    from mendro.collector.ports import FlagProvider
    from mendro.main import CompositeFlagProvider
    from mendro.planners.llm_flags import LLMFlagProvider

    incident_flags = FakeFlags(incident=False, llm=False)
    llm_flags = LLMFlagProvider()
    composite = CompositeFlagProvider(incident_flags=incident_flags, llm_flags=llm_flags)
    assert isinstance(composite, FlagProvider)

    assert composite.during_incident() is False
    assert composite.llm_running() is False

    incident_flags.incident = True
    assert composite.during_incident() is True
    assert composite.llm_running() is False

    with llm_flags.active():
        assert composite.during_incident() is True
        assert composite.llm_running() is True

    assert composite.during_incident() is True
    assert composite.llm_running() is False


def _test_policy() -> Policy:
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


def test_build_tracker_feed_uses_policy_scope_roots_and_shared_llm_flag() -> None:
    policy = _test_policy()
    clock = FakeClock(0.0)
    llm_flags = LLMFlagProvider()

    feed = build_tracker_feed(policy=policy, clock=clock, llm_flags=llm_flags)

    assert isinstance(feed, LiveTrackerFeed)
    # evidence is LinuxEvidenceSource with policy scope roots
    assert isinstance(feed._evidence, LinuxEvidenceSource)
    assert [str(p) for p in feed._evidence._scope_roots] == [
        str(Path("/sandbox/app/tmp").resolve(strict=False)),
        str(Path("/sandbox/app/logs").resolve(strict=False)),
        str(Path("/sandbox/app/config").resolve(strict=False)),
    ]
    # same flag object drives feed
    assert feed._llm_flags is llm_flags


def test_build_pipeline_wires_shared_llm_flag_into_collector_and_tracker_feed(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "test_pipeline_feed.db"
    col_settings = CollectorSettings(otel_enabled=False, db_path=str(db_file))
    det_settings = DetectorSettings()
    policy = _test_policy()
    llm_flags = LLMFlagProvider()
    clock = FakeClock(1000.0)

    with contextlib.ExitStack() as stack:
        pipeline = build_pipeline(
            collector_settings=col_settings,
            detector_settings=det_settings,
            thresholds=_TEST_THRESHOLDS,
            stack=stack,
            clock=clock,
            llm_flags=llm_flags,
            policy=policy,
        )

        # collector sees the same llm flag via composite
        flags = pipeline.collector_service._collector._flags
        assert isinstance(flags, CompositeFlagProvider)
        assert flags.llm_flags is llm_flags  # same object the recorder would use
        assert flags.llm_running() is False
        llm_flags.set_running(True)
        assert flags.llm_running() is True
        assert flags.during_incident() is False
        llm_flags.set_running(False)

        # tracker feed wired and uses same flag and same clock
        feed = pipeline.collector_service._tracker_feed
        assert isinstance(feed, LiveTrackerFeed)
        assert feed._llm_flags is llm_flags
        assert feed._clock is clock
        assert isinstance(feed._evidence, LinuxEvidenceSource)
