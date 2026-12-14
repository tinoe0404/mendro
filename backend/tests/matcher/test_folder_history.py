import pytest

from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.models.clock import FakeClock


def test_folder_growth_unknown_with_fewer_than_two_samples() -> None:
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock, max_samples=5)

    assert tracker.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"

    tracker.record("/sandbox/app/tmp", 1024)
    assert tracker.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"


def test_folder_growth_computes_rate_with_two_samples() -> None:
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock, max_samples=5)

    tracker.record("/sandbox/app/tmp", 1_000_000)
    clock.advance(60.0)
    tracker.record("/sandbox/app/tmp", 4_000_000)

    rate = tracker.growth_bytes_per_min("/sandbox/app/tmp")
    assert rate == 3_000_000.0


def test_folder_growth_ring_buffer_evicts_oldest() -> None:
    clock = FakeClock(0.0)
    tracker = FolderGrowthTracker(clock=clock, max_samples=3)

    tracker.record("/sandbox/app/logs", 100)
    clock.advance(60.0)
    tracker.record("/sandbox/app/logs", 200)
    clock.advance(60.0)
    tracker.record("/sandbox/app/logs", 500)
    clock.advance(60.0)
    tracker.record("/sandbox/app/logs", 800)

    # Ring buffer holds (60, 200), (120, 500), (180, 800) -> 600 bytes over 2 min = 300/min
    rate = tracker.growth_bytes_per_min("/sandbox/app/logs")
    assert rate == 300.0


def test_folder_growth_sample_from_evidence_handles_missing_gracefully() -> None:
    clock = FakeClock(100.0)
    tracker = FolderGrowthTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 2048, "exists": True},
            }
        }
    )

    assert tracker.sample_from_evidence("/sandbox/app/tmp", evidence) == 2048
    assert tracker.sample_from_evidence("/sandbox/app/missing", evidence) is None


def test_folder_growth_validation_and_error_paths() -> None:
    with pytest.raises(ValueError, match="max_samples must be at least 2"):
        FolderGrowthTracker(max_samples=1)

    clock = FakeClock(100.0)
    tracker = FolderGrowthTracker(clock=clock)
    with pytest.raises(ValueError, match="size_bytes must be non-negative"):
        tracker.record("/sandbox/app/tmp", -1)

    # Non-advancing clock returns "unknown"
    tracker.record("/sandbox/app/tmp", 100)
    tracker.record("/sandbox/app/tmp", 200)
    assert tracker.growth_bytes_per_min("/sandbox/app/tmp") == "unknown"

    # Non-numeric, bool, and negative size_bytes in path_info return None
    bad_ev = FakeEvidence(
        {
            "paths": {
                "/a": {"size_bytes": True},
                "/b": {"size_bytes": "not-an-int"},
                "/c": {"size_bytes": -5},
            }
        }
    )
    assert tracker.sample_from_evidence("/a", bad_ev) is None
    assert tracker.sample_from_evidence("/b", bad_ev) is None
    assert tracker.sample_from_evidence("/c", bad_ev) is None
