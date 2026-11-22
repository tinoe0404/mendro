from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import pytest

from mendro.detector.types import DetectionLevel, IncidentEvent
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock

if TYPE_CHECKING:
    from mendro.detector.tracker import IncidentTracker


def feed(
    tracker: "IncidentTracker",
    levels: Sequence[DetectionLevel],
    start: float = 0.0,
    step: float = 5.0,
) -> list[tuple[int, IncidentEvent]]:
    """Feed a sequence of detection levels into an IncidentTracker with a fixed time step.

    Args:
        tracker: The IncidentTracker instance.
        levels: Sequence of DetectionLevel values.
        start: Initial timestamp in seconds.
        step: Timestamp delta between samples in seconds.

    Returns:
        List of (index, IncidentEvent) pairs for all emitted events.
    """
    events: list[tuple[int, IncidentEvent]] = []
    ts = start
    for idx, level in enumerate(levels):
        for event in tracker.update(level, ts):
            events.append((idx, event))
        ts += step
    return events


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock(start_time=1700000000.0)


@pytest.fixture
def empty_fake_evidence() -> FakeEvidence:
    return FakeEvidence({})


@pytest.fixture
def feed_tracker() -> Any:
    return feed
