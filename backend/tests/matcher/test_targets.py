from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.targets import (
    identify_config_target,
    identify_disk_target,
    identify_memory_target,
    identify_stopped_service,
)
from mendro.models.clock import FakeClock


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
    target, rate = identify_disk_target(ev2, ["/sandbox/app/tmp", "/sandbox/app/logs"], tracker)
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
        evidence, ["/sandbox/app/tmp", "/sandbox/app/logs"], tracker
    )
    assert rate == "unknown"
    assert target == "/sandbox/app/logs"


def test_identify_memory_target_picks_steepest_ram_slope() -> None:
    evidence = FakeEvidence(
        {
            "processes": {
                "shopapp.service": {"pid": 101, "ram_mb": 600.0, "ram_slope_mb_per_min": 40.0},
                "worker.service": {"pid": 102, "ram_mb": 800.0, "ram_slope_mb_per_min": 0.0},
            }
        }
    )
    assert identify_memory_target(evidence, ["worker.service", "shopapp.service"]) == (
        "shopapp.service"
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
