"""Incident state machine tracking anomalous conditions and emitting lifecycle events.

Pure, deterministic state machine relying on standard library only. It knows nothing
about scores, models, scikit-learn, storage, the wall clock, or scheduling.
All decisions use the sample timestamps passed in.

States and Transition Rules:
+-------------------+--------------------+-----------------------------------------------------+
| Current State     | Input / Condition  | Actions and Next State                              |
+-------------------+--------------------+-----------------------------------------------------+
| IDLE              | level == NORMAL    | No action, emit nothing. State: IDLE                |
| IDLE              | level > NORMAL     | seq += 1, emit OPENED. Window and clear counter     |
|                   |                    | reset, sample recorded. If m == 1 and level==UPPER, |
|                   |                    | emit READY_FOR_PLANNING and set ready flag.         |
|                   |                    | State: OPEN                                         |
| OPEN              | level == NORMAL    | Record in window (False). clear_count += 1.         |
|                   |                    | If clear_count >= clear_samples: emit CLEARED,      |
|                   |                    | reset window & counter, clear ready flag.           |
|                   |                    | State: IDLE                                         |
|                   |                    | Else: State: OPEN                                   |
| OPEN              | level > NORMAL     | Record in window (is_upper). clear_count = 0.       |
|                   |                    | If window >= m uppers and not ready:                |
|                   |                    | emit READY_FOR_PLANNING and set ready flag.         |
|                   |                    | State: OPEN                                         |
| ANY               | gap > max_gap_s OR | Reset window and clear counter. Incident state,     |
|                   | ts <= previous_ts  | seq, and ready flag are preserved.                  |
+-------------------+--------------------+-----------------------------------------------------+

Thread Safety:
    Not thread-safe by design. The Detector (D6) invokes update() sequentially
    from a single execution path.
"""

import math
from typing import Self

from mendro.config.settings import DetectorSettings
from mendro.detector.persistence import PersistenceWindow
from mendro.detector.types import DetectionLevel, EventType, IncidentEvent


class IncidentTracker:
    """Deterministic incident tracker managing incident state and lifecycle events.

    Attributes:
        incident_open: True if an incident is currently open, False if idle.
        seq: Incident sequence counter (0 before the first incident).
        ready: True if READY_FOR_PLANNING has been emitted for current incident.
        last_timestamp: Timestamp of the most recent valid sample observed.
    """

    def __init__(
        self,
        persistence_m: int,
        persistence_n: int,
        clear_samples: int,
        max_gap_s: float,
    ) -> None:
        """Initialize the incident tracker.

        Args:
            persistence_m: Minimum upper samples in persistence window to reach ready.
            persistence_n: Total capacity of the persistence window.
            clear_samples: Number of consecutive normal samples required to clear.
            max_gap_s: Maximum allowed time gap between consecutive samples.

        Raises:
            ValueError: If clear_samples < 1, max_gap_s <= 0 or non-finite,
                        or if persistence_m / persistence_n violate window rules.
        """
        if (
            isinstance(clear_samples, bool)
            or not isinstance(clear_samples, int)
            or clear_samples < 1
        ):
            raise ValueError(f"clear_samples must be at least 1, got {clear_samples}")

        if not math.isfinite(max_gap_s) or max_gap_s <= 0:
            raise ValueError(f"max_gap_s must be a positive finite number, got {max_gap_s}")

        self._window = PersistenceWindow(m=persistence_m, n=persistence_n)
        self._clear_samples = clear_samples
        self._max_gap_s = float(max_gap_s)

        self._incident_open = False
        self._seq = 0
        self._ready = False
        self._last_timestamp: float | None = None
        self._clear_count = 0

    @classmethod
    def from_settings(cls, settings: DetectorSettings) -> Self:
        """Construct an IncidentTracker using application DetectorSettings defaults.

        Args:
            settings: DetectorSettings instance.

        Returns:
            Configured IncidentTracker instance.
        """
        return cls(
            persistence_m=settings.persistence_m,
            persistence_n=settings.persistence_n,
            clear_samples=settings.clear_samples,
            max_gap_s=settings.max_gap_s,
        )

    def update(self, level: DetectionLevel, timestamp: float) -> tuple[IncidentEvent, ...]:
        """Process an observed sample detection level and timestamp.

        Args:
            level: DetectionLevel of the sample.
            timestamp: Sample timestamp in seconds.

        Returns:
            Tuple of IncidentEvents emitted during this update (in occurrence order).

        Raises:
            ValueError: If timestamp is non-finite (leaves state unchanged).
        """
        if not math.isfinite(timestamp):
            raise ValueError(f"timestamp must be a finite number, got {timestamp}")

        # 1. Discontinuity check (gap, repeated, or backwards timestamp)
        if self._last_timestamp is not None:
            delta = timestamp - self._last_timestamp
            if delta > self._max_gap_s or timestamp <= self._last_timestamp:
                self._window.reset()
                self._clear_count = 0
        self._last_timestamp = timestamp

        events: list[IncidentEvent] = []

        # 2. State transition and event evaluation
        if not self._incident_open:
            if level > DetectionLevel.NORMAL:
                self._seq += 1
                self._incident_open = True
                self._ready = False
                self._window.reset()
                self._clear_count = 0

                events.append(
                    IncidentEvent(
                        type=EventType.OPENED,
                        seq=self._seq,
                        timestamp=timestamp,
                    )
                )

                # Record opening sample in persistence window (skips clear logic)
                is_upper = level == DetectionLevel.UPPER
                reached_m = self._window.update(is_upper)

                if reached_m and not self._ready:
                    self._ready = True
                    events.append(
                        IncidentEvent(
                            type=EventType.READY_FOR_PLANNING,
                            seq=self._seq,
                            timestamp=timestamp,
                        )
                    )
        else:
            # 3. Incident is already open
            is_upper = level == DetectionLevel.UPPER
            reached_m = self._window.update(is_upper)

            if level == DetectionLevel.NORMAL:
                self._clear_count += 1
                if self._clear_count >= self._clear_samples:
                    events.append(
                        IncidentEvent(
                            type=EventType.CLEARED,
                            seq=self._seq,
                            timestamp=timestamp,
                        )
                    )
                    self._incident_open = False
                    self._ready = False
                    self._window.reset()
                    self._clear_count = 0
            else:
                self._clear_count = 0

            if self._incident_open and not self._ready and reached_m:
                self._ready = True
                events.append(
                    IncidentEvent(
                        type=EventType.READY_FOR_PLANNING,
                        seq=self._seq,
                        timestamp=timestamp,
                    )
                )

        return tuple(events)

    @property
    def incident_open(self) -> bool:
        """True if an incident is currently open, False otherwise."""
        return self._incident_open

    @property
    def seq(self) -> int:
        """Current incident sequence number (0 before the first incident)."""
        return self._seq

    @property
    def ready(self) -> bool:
        """True if READY_FOR_PLANNING has been emitted for the current incident."""
        return self._ready

    @property
    def last_timestamp(self) -> float | None:
        """Timestamp of the most recent valid sample observed, or None."""
        return self._last_timestamp
