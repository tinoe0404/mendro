"""Flag provider bridging Detector incident state to the Collector FlagProvider protocol."""

from mendro.detector.detector import Detector


class DetectorFlags:
    """FlagProvider implementation backed by an active Detector instance.

    Thread-safe because Detector.incident_confirmed is thread-safe.
    Does not import mendro.collector, preserving architecture boundaries.
    """

    def __init__(self, detector: Detector) -> None:
        """Initialize DetectorFlags with a reference to a Detector.

        Args:
            detector: The active Detector instance tracking incident state.
        """
        self._detector = detector

    def during_incident(self) -> bool:
        """Return True if a confirmed incident is currently in progress.

        This sample was taken while a confirmed incident was in progress
        (the sample after the READY event is the first flagged one).
        """
        return self._detector.incident_confirmed

    def llm_running(self) -> bool:
        """Return False: detector does not track local LLM inference state."""
        return False
