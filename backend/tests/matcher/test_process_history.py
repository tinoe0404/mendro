import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.models.clock import FakeClock


def test_process_memory_unknown_with_fewer_than_two_samples() -> None:
    clock = FakeClock(1000.0)
    tracker = ProcessMemoryTracker(clock=clock, max_samples=5)

    assert tracker.ram_rise_pct("shopapp.service") == "unknown"

    tracker.record("shopapp.service", 4.0)
    assert tracker.ram_rise_pct("shopapp.service") == "unknown"


def test_process_memory_computes_rise_with_two_samples() -> None:
    clock = FakeClock(1000.0)
    tracker = ProcessMemoryTracker(clock=clock, max_samples=5)

    tracker.record("shopapp.service", 4.0)
    clock.advance(60.0)
    tracker.record("shopapp.service", 14.75)

    rise = tracker.ram_rise_pct("shopapp.service")
    assert rise == 10.75


def test_process_memory_validation_and_error_paths() -> None:
    with pytest.raises(ValueError, match="max_samples must be at least 2"):
        ProcessMemoryTracker(max_samples=1)

    clock = FakeClock(100.0)
    tracker = ProcessMemoryTracker(clock=clock)
    with pytest.raises(ValueError, match="ram_pct must be non-negative"):
        tracker.record("shopapp.service", -0.5)

    # Non-advancing clock returns "unknown"
    tracker.record("shopapp.service", 4.0)
    tracker.record("shopapp.service", 20.0)
    assert tracker.ram_rise_pct("shopapp.service") == "unknown"

    bad_ev = FakeEvidence(
        {
            "processes": {
                "a": {"pid": 1, "ram_pct": True},
                "b": {"pid": 2, "ram_pct": "bad"},
                "c": {"pid": 3, "ram_pct": -1.0},
            }
        }
    )
    assert tracker.sample_from_evidence("a", bad_ev) is None
    assert tracker.sample_from_evidence("b", bad_ev) is None
    assert tracker.sample_from_evidence("c", bad_ev) is None
    assert tracker.sample_from_evidence("missing", bad_ev) is None
