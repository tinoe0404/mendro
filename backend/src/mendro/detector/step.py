"""DetectionStep: sample export adapter connecting Collector to Detector and ScoreSink.

Structurally satisfies the collector's SampleExporter protocol without importing
mendro.collector, preserving architecture layering boundaries.
"""

from __future__ import annotations

import logging

from mendro.detector.detector import Detector
from mendro.detector.ports import ScoreSink
from mendro.models.core import Sample

__all__ = ["DetectionStep"]

logger = logging.getLogger(__name__)


class DetectionStep:
    """Exports collected samples into the Detector pipeline and persists the result.

    Structurally implements SampleExporter:
        1. Advances detection state by calling `detector.observe(sample)` FIRST.
        2. Persists the evaluation via `sink.write_detection(...)`. Exceptions from
           the sink propagate to the caller without unwinding the detector's state.
        3. Logs emitted lifecycle events at INFO (one line per event).
    """

    def __init__(self, detector: Detector, sink: ScoreSink) -> None:
        """Initialize DetectionStep with an active Detector and ScoreSink.

        Args:
            detector: Core anomaly detector instance.
            sink: Persistent store sink for scored samples.
        """
        self._detector = detector
        self._sink = sink

    def export(self, sample: Sample) -> None:
        """Evaluate a sample with the detector and record the result in the sink.

        Args:
            sample: The metric sample collected in this tick.
        """
        # Step 1: Observe sample first to advance incident state
        detection = self._detector.observe(sample)

        # Step 2: Log any incident lifecycle events emitted
        for event in detection.events:
            logger.info(
                "incident %s %s at %s",
                event.seq,
                event.type.name,
                sample.timestamp,
            )

        # Step 3: Write detection to sink (sink exceptions propagate unchanged)
        self._sink.write_detection(
            sample.timestamp,
            detection.score,
            detection.level,
        )
