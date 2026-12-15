import pytest

from mendro.config.settings import MatcherSettings
from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.matcher.targets import (
    identify_config_target,
    identify_disk_target,
    identify_memory_target,
    identify_stopped_service,
)
from mendro.models.clock import FakeClock


def _disk_evidence(disk_growth: float, tmp_size: int, logs_size: int) -> FakeEvidence:
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 20.0,
                "ram_pct": 30.0,
                "disk_pct": 85.0,
                "disk_growth_pct_per_min": disk_growth,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": tmp_size, "exists": True},
                "/sandbox/app/logs": {"size_bytes": logs_size, "exists": True},
            },
        }
    )


def test_identify_disk_target_picks_fastest_growing_folder() -> None:
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)

    ev1 = _disk_evidence(1.5, tmp_size=10_000_000, logs_size=50_000_000)
    tracker.sample_from_evidence("/sandbox/app/tmp", ev1)
    tracker.sample_from_evidence("/sandbox/app/logs", ev1)

    clock.advance(60.0)
    ev2 = _disk_evidence(1.5, tmp_size=40_000_000, logs_size=51_000_000)
    target, rate = identify_disk_target(
        ev2,
        ["/sandbox/app/tmp", "/sandbox/app/logs"],
        tracker,
        min_disk_growth_pct_per_min=MatcherSettings().disk_temp_growth_pct_per_min,
    )
    assert target == "/sandbox/app/tmp"
    assert rate == 30_000_000.0


def test_identify_disk_target_falls_back_to_size_plus_disk_growth_when_unknown() -> None:
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))
    evidence = _disk_evidence(1.2, tmp_size=5_000_000, logs_size=120_000_000)
    target, rate = identify_disk_target(
        evidence,
        ["/sandbox/app/tmp", "/sandbox/app/logs"],
        tracker,
        min_disk_growth_pct_per_min=MatcherSettings().disk_logs_growth_pct_per_min,
    )
    assert rate == "unknown"
    assert target == "/sandbox/app/logs"


@pytest.mark.parametrize(
    ("growth", "threshold", "expected"),
    [
        (0.49, 0.5, None),
        (0.5, 0.5, "/sandbox/app/tmp"),
        (0.51, 0.5, "/sandbox/app/tmp"),
        (0.19, 0.2, None),
        (0.2, 0.2, "/sandbox/app/tmp"),
        (0.21, 0.2, "/sandbox/app/tmp"),
    ],
)
def test_identify_disk_target_threshold_boundaries(
    growth: float, threshold: float, expected: str | None
) -> None:
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))
    ev = _disk_evidence(growth, tmp_size=50_000_000, logs_size=10_000_000)
    target, _ = identify_disk_target(
        ev,
        ["/sandbox/app/tmp", "/sandbox/app/logs"],
        tracker,
        min_disk_growth_pct_per_min=threshold,
    )
    assert target == expected


def test_identify_memory_target_unknown_with_no_history() -> None:
    settings = MatcherSettings()
    mem_tracker = ProcessMemoryTracker(clock=FakeClock(1000.0))
    ev = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {"pid": 101, "ram_mb": 600.0, "ram_pct": 25.0, "cpu_pct": 10.0}
            }
        }
    )
    # Only 1 sample -> rise is "unknown" -> must return None (never a guessed rate)
    assert (
        identify_memory_target(
            ev,
            ["shopapp.service"],
            mem_tracker,
            min_ram_rise_pct=settings.memory_leak_ram_rise_pct,
        )
        is None
    )


def test_identify_memory_target_picks_steepest_ram_rise() -> None:
    settings = MatcherSettings()
    clock = FakeClock(1000.0)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    ev1 = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {"pid": 101, "ram_mb": 200.0, "ram_pct": 4.0, "cpu_pct": 10.0},
                "worker.service": {"pid": 102, "ram_mb": 400.0, "ram_pct": 10.0, "cpu_pct": 5.0},
            }
        }
    )
    mem_tracker.sample_from_evidence("shopapp.service", ev1)
    mem_tracker.sample_from_evidence("worker.service", ev1)

    clock.advance(60.0)
    ev2 = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {"pid": 101, "ram_mb": 700.0, "ram_pct": 16.0, "cpu_pct": 12.0},
                "worker.service": {"pid": 102, "ram_mb": 405.0, "ram_pct": 10.1, "cpu_pct": 5.0},
            }
        }
    )
    assert (
        identify_memory_target(
            ev2,
            ["worker.service", "shopapp.service"],
            mem_tracker,
            min_ram_rise_pct=settings.memory_leak_ram_rise_pct,
        )
        == "shopapp.service"
    )


@pytest.mark.parametrize(
    ("second_ram_pct", "expected"),
    [
        (13.9, None),  # rise = 9.9 < 10.0
        (14.0, "shopapp.service"),  # rise = 10.0 == 10.0
        (14.1, "shopapp.service"),  # rise = 10.1 > 10.0
    ],
)
def test_identify_memory_target_threshold_boundaries(
    second_ram_pct: float, expected: str | None
) -> None:
    settings = MatcherSettings()
    clock = FakeClock(1000.0)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    ev1 = FakeEvidence(
        {"processes": {"shopapp.service": {"pid": 101, "ram_mb": 200.0, "ram_pct": 4.0}}}
    )
    mem_tracker.sample_from_evidence("shopapp.service", ev1)

    clock.advance(60.0)
    ev2 = FakeEvidence(
        {"processes": {"shopapp.service": {"pid": 101, "ram_mb": 600.0, "ram_pct": second_ram_pct}}}
    )
    assert (
        identify_memory_target(
            ev2,
            ["shopapp.service"],
            mem_tracker,
            min_ram_rise_pct=settings.memory_leak_ram_rise_pct,
        )
        == expected
    )


def test_identify_stopped_service() -> None:
    evidence = FakeEvidence(
        {
            "services": {
                "shopapp.service": {"active_state": "active"},
                "postgresql.service": {"active_state": "failed"},
            }
        }
    )
    assert (
        identify_stopped_service(evidence, ["shopapp.service", "postgresql.service"])
        == "postgresql.service"
    )


def test_identify_config_target_returns_target_without_checking_backup_and_validates_scope() -> (
    None
):
    # Even when backup is missing or checksum_matches=False, matcher returns the target;
    # verifier check 6 owns backup existence and checksum checks.
    bad_backup_ev = FakeEvidence(
        {
            "backups": {
                "/sandbox/app/config/settings.yaml": {
                    "exists": False,
                    "checksum_matches": False,
                }
            }
        }
    )
    assert (
        identify_config_target(
            bad_backup_ev,
            ["/sandbox/app/config/settings.yaml"],
            scope_roots=["/sandbox/app/config"],
        )
        == "/sandbox/app/config/settings.yaml"
    )

    # Out-of-scope config_paths are rejected with ValueError
    with pytest.raises(ValueError, match="outside policy scope roots"):
        identify_config_target(
            bad_backup_ev,
            ["/etc/passwd"],
            scope_roots=["/sandbox/app/config"],
        )


def test_identify_targets_error_and_missing_paths() -> None:
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))
    mem_tracker = ProcessMemoryTracker(clock=FakeClock(1000.0))

    no_paths_ev = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 90.0,
                "disk_growth_pct_per_min": 1.0,
                "net_kbps": 0.0,
                "during_incident": True,
                "llm_running": False,
            }
        }
    )
    assert identify_disk_target(
        no_paths_ev,
        ["/sandbox/app/tmp"],
        tracker,
        min_disk_growth_pct_per_min=0.5,
    ) == (None, "unknown")

    bad_mem_ev = FakeEvidence({"processes": {"shopapp.service": {"pid": 101, "ram_pct": True}}})
    assert (
        identify_memory_target(bad_mem_ev, ["shopapp.service"], mem_tracker, min_ram_rise_pct=10.0)
        is None
    )

    assert (
        identify_config_target(
            FakeEvidence({}),
            [],
            scope_roots=["/sandbox/app/config"],
        )
        is None
    )
