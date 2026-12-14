import pytest

from mendro.config.settings import MatcherSettings
from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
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

    ev1 = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 20.0,
                "ram_pct": 30.0,
                "disk_pct": 70.0,
                "disk_growth_pct_per_min": 1.5,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 10_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 50_000_000, "exists": True},
            },
        }
    )
    tracker.sample_from_evidence("/sandbox/app/tmp", ev1)
    tracker.sample_from_evidence("/sandbox/app/logs", ev1)

    clock.advance(60.0)
    ev2 = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1060.0,
                "cpu_pct": 20.0,
                "ram_pct": 30.0,
                "disk_pct": 72.0,
                "disk_growth_pct_per_min": 1.5,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 40_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 51_000_000, "exists": True},
            },
        }
    )
    target, rate = identify_disk_target(
        ev2,
        ["/sandbox/app/tmp", "/sandbox/app/logs"],
        tracker,
        min_disk_growth_pct_per_min=MatcherSettings().disk_temp_growth_pct_per_min,
    )
    assert target == "/sandbox/app/tmp"
    assert rate == 30_000_000.0


def test_identify_disk_target_falls_back_to_size_plus_disk_growth_when_unknown() -> None:
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)

    evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 20.0,
                "ram_pct": 30.0,
                "disk_pct": 85.0,
                "disk_growth_pct_per_min": 1.2,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 5_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 120_000_000, "exists": True},
            },
        }
    )
    target, rate = identify_disk_target(
        evidence,
        ["/sandbox/app/tmp", "/sandbox/app/logs"],
        tracker,
        min_disk_growth_pct_per_min=MatcherSettings().disk_logs_growth_pct_per_min,
    )
    assert rate == "unknown"
    assert target == "/sandbox/app/logs"


def test_identify_memory_target_picks_steepest_ram_slope() -> None:
    settings = MatcherSettings()
    evidence = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {
                    "pid": 101,
                    "ram_mb": 600.0,
                    "ram_rise_pct": 18.0,
                    "ram_slope_mb_per_min": 40.0,
                },
                "worker.service": {
                    "pid": 102,
                    "ram_mb": 800.0,
                    "ram_rise_pct": 20.0,
                    "ram_slope_mb_per_min": 0.0,
                },
            }
        }
    )
    assert (
        identify_memory_target(
            evidence,
            ["worker.service", "shopapp.service"],
            min_ram_rise_pct=settings.memory_leak_ram_rise_pct,
        )
        == "shopapp.service"
    )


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


@pytest.mark.parametrize(
    ("ram_rise_pct", "expected"),
    [
        (14.9, None),
        (15.0, "shopapp.service"),
        (15.1, "shopapp.service"),
    ],
)
def test_identify_memory_target_threshold_boundaries(
    ram_rise_pct: float, expected: str | None
) -> None:
    settings = MatcherSettings()
    ev = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {
                    "pid": 101,
                    "ram_mb": 600.0,
                    "ram_rise_pct": ram_rise_pct,
                    "ram_slope_mb_per_min": 20.0,
                }
            }
        }
    )
    assert (
        identify_memory_target(
            ev,
            ["shopapp.service"],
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


def test_identify_config_target() -> None:
    evidence = FakeEvidence(
        {
            "backups": {
                "/sandbox/app/config/settings.yaml": {
                    "exists": True,
                    "checksum_matches": True,
                }
            }
        }
    )
    assert (
        identify_config_target(evidence, ["/sandbox/app/config/settings.yaml"])
        == "/sandbox/app/config/settings.yaml"
    )


def test_identify_targets_error_and_missing_paths() -> None:
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))

    # Disk: metrics ok with growth >= 0.5, but path_info missing -> (None, "unknown")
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

    # Memory: non-numeric / bool ram_rise_pct is ignored safely
    bad_mem_ev = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {"pid": 101, "ram_rise_pct": True},
            }
        }
    )
    assert identify_memory_target(bad_mem_ev, ["shopapp.service"], min_ram_rise_pct=15.0) is None

    # Config: EvidenceError and checksum_matches=False both return None
    err_cfg_ev = FakeEvidence({"errors": {"backup_info": "disk read failed"}})
    assert identify_config_target(err_cfg_ev, ["/sandbox/app/config/settings.yaml"]) is None

    bad_sum_ev = FakeEvidence(
        {
            "backups": {
                "/sandbox/app/config/settings.yaml": {
                    "exists": True,
                    "checksum_matches": False,
                }
            }
        }
    )
    assert identify_config_target(bad_sum_ev, ["/sandbox/app/config/settings.yaml"]) is None
