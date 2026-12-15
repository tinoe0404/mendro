"""Application composition root.

Wires concrete adapters to core services using dependency injection.
This is the only module where all concrete collector, detector, storage, and
telemetry classes meet.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Mapping
from dataclasses import dataclass

from mendro.collector.collector import Collector
from mendro.collector.fanout import FanOutExporter
from mendro.collector.otel import OtelSampleExporter
from mendro.collector.own_processes import OwnProcessSet
from mendro.collector.ports import FlagProvider, NullFlags, SampleExporter
from mendro.collector.reader import PsutilReader
from mendro.collector.service import CollectorService
from mendro.config.settings import CollectorSettings, DetectorSettings
from mendro.detector.detector import Detector
from mendro.detector.flags import DetectorFlags
from mendro.detector.limits import FixedLimits
from mendro.detector.retrain import Retrainer
from mendro.detector.service import DetectorService
from mendro.detector.step import DetectionStep
from mendro.models.clock import Clock, SystemClock
from mendro.models.core import Policy
from mendro.storage.sample_repository import SqliteSampleRepository

__all__ = [
    "CompositeFlagProvider",
    "Pipeline",
    "build_collector_service",
    "build_pipeline",
    "thresholds_from_policy",
]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompositeFlagProvider:
    """Combines an incident FlagProvider and an LLM FlagProvider."""

    incident_flags: FlagProvider
    llm_flags: FlagProvider

    def during_incident(self) -> bool:
        """Return True if an incident is currently confirmed."""
        return self.incident_flags.during_incident()

    def llm_running(self) -> bool:
        """Return True if local LLM inference is currently active."""
        return self.llm_flags.llm_running()


@dataclass(frozen=True)
class Pipeline:
    """Composite container holding the wired collector and detector services."""

    collector_service: CollectorService
    detector_service: DetectorService
    detector: Detector


# ---------------------------------------------------------------------------
# Private Shared Helpers
# ---------------------------------------------------------------------------


def _resolve_clock(clock: Clock | None) -> Clock:
    """Return injected clock or fallback to default SystemClock."""
    return clock if clock is not None else SystemClock()


def _log_collector_warnings(settings: CollectorSettings) -> None:
    """Log any operational collector configuration warnings."""
    for warning in settings.config_warnings():
        logger.warning(warning)


def _log_detector_warnings(settings: DetectorSettings, sample_interval_s: float) -> None:
    """Log any operational detector configuration warnings."""
    for warning in settings.config_warnings(sample_interval_s=sample_interval_s):
        logger.warning(warning)


def _open_repository(db_path: str, stack: contextlib.ExitStack) -> SqliteSampleRepository:
    """Open the SQLite sample repository and register lifecycle close with the stack."""
    repo = SqliteSampleRepository(db_path=db_path)
    stack.enter_context(repo)
    return repo


def _build_otel_exporter(enabled: bool, stack: contextlib.ExitStack) -> OtelSampleExporter | None:
    """Instantiate OpenTelemetry exporter if enabled and register lifecycle close."""
    if not enabled:
        return None
    exporter = OtelSampleExporter()
    stack.enter_context(exporter)
    return exporter


def _build_collector(settings: CollectorSettings, clock: Clock, flags: FlagProvider) -> Collector:
    """Build the Collector with hardware metric reader and own-process exclusion."""
    own_processes = OwnProcessSet(own_process_names=settings.own_process_names)
    reader = PsutilReader(disk_path=settings.disk_path, own=own_processes)
    return Collector.from_settings(
        settings=settings,
        reader=reader,
        clock=clock,
        flags=flags,
    )


# ---------------------------------------------------------------------------
# Public Factories
# ---------------------------------------------------------------------------


def thresholds_from_policy(policy: Policy) -> Mapping[str, float]:
    """Extract the fixed threshold limits mapping from a loaded Policy instance."""
    return policy.thresholds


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
    _log_collector_warnings(settings)
    time_source = _resolve_clock(clock)
    flag_source = flags if flags is not None else NullFlags()

    collector = _build_collector(settings, time_source, flag_source)
    repo = _open_repository(settings.db_path, stack)
    exporter = _build_otel_exporter(settings.otel_enabled, stack)

    return CollectorService(
        collector=collector,
        store=repo,
        clock=time_source,
        settings=settings,
        exporter=exporter,
        pruner=repo,
    )


def build_pipeline(
    collector_settings: CollectorSettings,
    detector_settings: DetectorSettings,
    thresholds: Mapping[str, float],
    stack: contextlib.ExitStack,
    clock: Clock | None = None,
) -> Pipeline:
    """Build and wire the complete collector and detector pipeline with real adapters.

    Intended Service Start / Stop Order (for agent entry point in V6):
        1. Start DetectorService first: its initial retrain check runs synchronously
           at start(), so an agent restarting with an existing database leaves cold
           start immediately if sufficient training data exists.
        2. Start CollectorService second: periodic collection ticks begin, feeding
           samples through FanOutExporter into both telemetry and DetectionStep.
        3. On shutdown, stop in reverse: stop CollectorService first so no new
           samples are gathered while the detector is shutting down, then stop
           DetectorService.
        Note: main.py builds and wires the pipeline components but does NOT start
        any schedulers or background threads.

    Wiring Order:
        - repository (stack-owned)
        - FixedLimits.from_thresholds(thresholds)
        - Detector.from_settings(detector_settings, limits) (no scorer: cold start)
        - DetectorFlags(detector)
        - Optional OpenTelemetry exporter (if enabled, stack-owned)
        - FanOutExporter([otel, DetectionStep(detector, repository)]) if OTel enabled,
          otherwise FanOutExporter([DetectionStep(detector, repository)])
        - Collector.from_settings with the flags
        - CollectorService(collector, repository, clock, collector_settings, exporter, pruner=repo)
        - Retrainer(repository, detector_settings, clock)
        - DetectorService(detector, retrainer, clock, detector_settings)

    Args:
        collector_settings: Configuration for the metric collector.
        detector_settings: Configuration for anomaly detection and retraining.
        thresholds: Fixed policy threshold limits mapping (cpu_pct, ram_pct, etc.).
        stack: ExitStack managing lifecycle cleanup for opened resources.
        clock: Injected clock source (defaults to SystemClock).

    Returns:
        Pipeline: Frozen dataclass with wired collector_service, detector_service, and detector.
    """
    _log_collector_warnings(collector_settings)
    _log_detector_warnings(detector_settings, collector_settings.interval_s)
    time_source = _resolve_clock(clock)

    # 1. Persistent storage (registers cleanup with stack)
    repo = _open_repository(collector_settings.db_path, stack)

    # 2. Fixed limits hard floor from policy thresholds
    limits = FixedLimits.from_thresholds(thresholds)

    # 3. Anomaly detector in cold-start mode (no initial scorer)
    detector = Detector.from_settings(settings=detector_settings, limits=limits)

    # 4. DetectorFlags bridging detector state back to collector
    flags = DetectorFlags(detector)

    # 5. Composite FanOutExporter: OTel (if enabled) then DetectionStep
    exporters: list[SampleExporter] = []
    otel_exporter = _build_otel_exporter(collector_settings.otel_enabled, stack)
    if otel_exporter is not None:
        exporters.append(otel_exporter)

    detection_step = DetectionStep(detector=detector, sink=repo)
    exporters.append(detection_step)
    fanout = FanOutExporter(exporters)

    # 6. Core sample collector wired with DetectorFlags
    collector = _build_collector(collector_settings, time_source, flags)

    # 7. CollectorService (unstarted)
    collector_service = CollectorService(
        collector=collector,
        store=repo,
        clock=time_source,
        settings=collector_settings,
        exporter=fanout,
        pruner=repo,
    )

    # 8. Retrainer querying the repository as TrainingSource
    retrainer = Retrainer(
        source=repo,
        settings=detector_settings,
        clock=time_source,
    )

    # 9. DetectorService (unstarted)
    detector_service = DetectorService(
        detector=detector,
        retrainer=retrainer,
        clock=time_source,
        settings=detector_settings,
    )

    return Pipeline(
        collector_service=collector_service,
        detector_service=detector_service,
        detector=detector,
    )
