"""Tests for main application composition root and build_collector_service."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

import pytest

from mendro.collector.fakes import FakeFlags, make_sample
from mendro.collector.otel import OtelSampleExporter
from mendro.collector.ports import ExportError
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings
from mendro.main import build_collector_service
from mendro.models.clock import FakeClock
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
