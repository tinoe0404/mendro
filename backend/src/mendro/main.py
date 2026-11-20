"""Application composition root.

Wires concrete adapters to core services using dependency injection.
This is the only module where all concrete collector, storage, and
telemetry classes meet.
"""

from __future__ import annotations

import contextlib
import logging

from mendro.collector.collector import Collector
from mendro.collector.otel import OtelSampleExporter
from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.ports import FlagProvider, NullFlags
from mendro.collector.reader import PsutilReader
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings
from mendro.models.clock import Clock, SystemClock
from mendro.storage.sample_repository import SqliteSampleRepository

__all__ = ["build_collector_service"]

logger = logging.getLogger(__name__)


def build_collector_service(
    settings: CollectorSettings,
    stack: contextlib.ExitStack,
    clock: Clock | None = None,
    flags: FlagProvider | None = None,
) -> CollectorService:
    """Build and wire a CollectorService instance with real adapters.

    Args:
        settings: Collector configuration settings.
        stack: ExitStack managing lifecycle cleanup for opened resources.
        clock: Injected clock source (defaults to SystemClock).
        flags: Injected flag provider (defaults to NullFlags).

    Returns:
        CollectorService: Wired service instance ready to be started.
    """
    # Log any operational configuration warnings
    for warning in settings.config_warnings():
        logger.warning(warning)

    time_source = clock if clock is not None else SystemClock()
    flag_source = flags if flags is not None else NullFlags()

    # Hardware metric reader with own-process load exclusion
    own_processes = OwnProcessSet(own_process_names=settings.own_process_names)
    reader = PsutilReader(disk_path=settings.disk_path, own=own_processes)

    # Core sample collector
    collector = Collector.from_settings(
        settings=settings,
        reader=reader,
        clock=time_source,
        flags=flag_source,
    )

    # Persistent storage (registers cleanup with stack)
    repo = SqliteSampleRepository(db_path=settings.db_path)
    stack.enter_context(repo)

    # Optional OpenTelemetry exporter (registers cleanup with stack)
    exporter: OtelSampleExporter | None = None
    if settings.otel_enabled:
        exporter = OtelSampleExporter()
        stack.enter_context(exporter)

    # Wire and return service unstarted; repo acts as store and retention pruner
    return CollectorService(
        collector=collector,
        store=repo,
        clock=time_source,
        settings=settings,
        exporter=exporter,
        pruner=repo,
    )
