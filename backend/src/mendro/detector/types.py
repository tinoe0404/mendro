"""Core data types and enums for the anomaly detector."""

import math
from enum import IntEnum, StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DetectionLevel(IntEnum):
    """Detection severity level ordered from normal to upper limit."""

    NORMAL = 0
    LOWER = 1
    UPPER = 2


class DetectionMode(StrEnum):
    """Operating mode of the detector."""

    COLD_START = "cold_start"
    MODEL = "model"


class DetectionSource(StrEnum):
    """Source determining the active detection level."""

    NONE = "none"
    MODEL = "model"
    LIMIT = "limit"


class EventType(StrEnum):
    """Lifecycle event types emitted by the incident tracker."""

    OPENED = "opened"
    READY_FOR_PLANNING = "ready_for_planning"
    CLEARED = "cleared"


class IncidentEvent(BaseModel):
    """Frozen record of an incident state transition event."""

    model_config = ConfigDict(frozen=True)

    type: EventType
    seq: int
    timestamp: float

    @model_validator(mode="after")
    def validate_rules(self) -> "IncidentEvent":
        if self.seq < 1:
            raise ValueError("seq must be at least 1")
        if not math.isfinite(self.timestamp):
            raise ValueError("timestamp must be a finite number")
        return self


class Detection(BaseModel):
    """Frozen result of observing a single metric sample."""

    model_config = ConfigDict(frozen=True)

    timestamp: float
    score: float | None = None
    level: DetectionLevel
    source: DetectionSource
    mode: DetectionMode
    events: tuple[IncidentEvent, ...] = Field(default_factory=tuple)
    incident_open: bool

    @model_validator(mode="after")
    def validate_rules(self) -> "Detection":
        if not math.isfinite(self.timestamp):
            raise ValueError("timestamp must be a finite number")

        if self.score is not None and not math.isfinite(self.score):
            raise ValueError("score must be a finite number")

        if self.mode == DetectionMode.COLD_START and self.score is not None:
            raise ValueError("mode COLD_START requires score to be None")

        if self.mode == DetectionMode.MODEL and self.score is None:
            raise ValueError("mode MODEL requires a finite score")

        if self.level == DetectionLevel.NORMAL and self.source != DetectionSource.NONE:
            raise ValueError("level NORMAL requires source NONE")

        if self.level > DetectionLevel.NORMAL and self.source not in (
            DetectionSource.MODEL,
            DetectionSource.LIMIT,
        ):
            raise ValueError("level above NORMAL requires source MODEL or LIMIT")

        return self
