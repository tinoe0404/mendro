"""Flag provider bridging Detector incident state to the Collector FlagProvider protocol."""

from mendro.detector.detector import Detector


class DetectorFlags:
    """FlagProvider implementation backed by an active Detector instance.

    Thread-safe because Detector.incident_open is thread-safe.
    Does not import mendro.collector, preserving architecture boundaries.
    """

    def __init__(self, detector: Detector) -> None:
        """Initialize DetectorFlags with a reference to a Detector.

        Args:
            detector: The active Detector instance tracking incident state.
        """
        self._detector = detector

    def during_incident(self) -> bool:
        """Return True if an incident is currently open in the detector."""
        return self._detector.incident_open

    def llm_running(self) -> bool:
        """Return False: detector does not track local LLM inference state."""
        return False
