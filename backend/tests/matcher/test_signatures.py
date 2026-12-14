from mendro.config.loader import load_policy
from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.signatures import match_fault
from mendro.models.clock import FakeClock
from mendro.models.enums import FaultType


def _metrics(
    *,
    cpu_pct: float = 20.0,
    ram_pct: float = 30.0,
    disk_pct: float = 50.0,
    disk_growth: float = 0.0,
) -> dict[str, object]:
    return {
        "timestamp": 1000.0,
        "cpu_pct": cpu_pct,
        "ram_pct": ram_pct,
        "disk_pct": disk_pct,
        "disk_growth_pct_per_min": disk_growth,
        "net_kbps": 1.0,
        "during_incident": True,
        "llm_running": False,
    }


def test_match_fault_known_types() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)

    evidence = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=92.0, disk_growth=1.5),
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 400_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 10_000_000, "exists": True},
            },
            "processes": {
                "shopapp.service": {
                    "pid": 101,
                    "ram_mb": 650.0,
                    "ram_rise_pct": 18.0,
                    "ram_slope_mb_per_min": 25.0,
                }
            },
            "services": {"postgresql.service": {"active_state": "failed"}},
            "backups": {
                "/sandbox/app/config/settings.yaml": {
                    "exists": True,
                    "checksum_matches": True,
                }
            },
        }
    )

    m_temp = match_fault(FaultType.DISK_TEMP_FILES, evidence, policy, tracker)
    assert m_temp.fault_type == FaultType.DISK_TEMP_FILES
    assert m_temp.target == "/sandbox/app/tmp"

    m_logs = match_fault(FaultType.DISK_LOGS, evidence, policy, tracker)
    assert m_logs.fault_type == FaultType.DISK_LOGS
    assert m_logs.target == "/sandbox/app/logs"

    m_mem = match_fault(FaultType.MEMORY_LEAK, evidence, policy, tracker)
    assert m_mem.fault_type == FaultType.MEMORY_LEAK
    assert m_mem.target == "shopapp.service"

    m_svc = match_fault(FaultType.SERVICE_DOWN, evidence, policy, tracker)
    assert m_svc.fault_type == FaultType.SERVICE_DOWN
    assert m_svc.target == "postgresql.service"

    m_cfg = match_fault(FaultType.CONFIG_ERROR, evidence, policy, tracker)
    assert m_cfg.fault_type == FaultType.CONFIG_ERROR
    assert m_cfg.target == "/sandbox/app/config/settings.yaml"


def test_match_fault_unknown_infers_stopped_service() -> None:
    policy = load_policy()
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))
    evidence = FakeEvidence(
        {
            "metrics": _metrics(cpu_pct=50.0),
            "services": {"postgresql.service": {"active_state": "inactive"}},
        }
    )
    matched = match_fault(FaultType.UNKNOWN, evidence, policy, tracker)
    assert matched.fault_type == FaultType.SERVICE_DOWN
    assert matched.target == "postgresql.service"


def test_match_fault_unknown_stays_unknown_when_nothing_matches() -> None:
    policy = load_policy()
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))
    evidence = FakeEvidence({"metrics": _metrics()})
    matched = match_fault(FaultType.UNKNOWN, evidence, policy, tracker)
    assert matched.fault_type == FaultType.UNKNOWN
    assert matched.target is None


def test_match_fault_unknown_infers_disk_and_memory_and_explicit_config() -> None:
    policy = load_policy()
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))

    disk_ev = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=92.0, disk_growth=0.6),
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 400_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 10_000_000, "exists": True},
            },
        }
    )
    m_disk = match_fault(FaultType.UNKNOWN, disk_ev, policy, tracker)
    assert m_disk.fault_type == FaultType.DISK_TEMP_FILES
    assert m_disk.target == "/sandbox/app/tmp"

    mem_ev = FakeEvidence(
        {
            "metrics": _metrics(ram_pct=92.0),
            "processes": {
                "shopapp.service": {"pid": 101, "ram_rise_pct": 16.0, "ram_slope_mb_per_min": 10.0}
            },
        }
    )
    m_mem = match_fault(FaultType.UNKNOWN, mem_ev, policy, tracker)
    assert m_mem.fault_type == FaultType.MEMORY_LEAK
    assert m_mem.target == "shopapp.service"

    cfg_ev = FakeEvidence(
        {
            "metrics": _metrics(),
            "backups": {
                "/sandbox/app/config/custom.yaml": {"exists": True, "checksum_matches": True}
            },
        }
    )
    m_cfg = match_fault(
        FaultType.CONFIG_ERROR,
        cfg_ev,
        policy,
        tracker,
        config_paths=["/sandbox/app/config/custom.yaml"],
    )
    assert m_cfg.target == "/sandbox/app/config/custom.yaml"


def test_matcher_never_picks_targets_outside_policy_scope_roots() -> None:
    policy = load_policy()
    tracker = FolderGrowthTracker(clock=FakeClock(1000.0))

    # Evidence has ONLY out-of-policy failing services, growing folders, leaking processes, configs
    out_of_policy_ev = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=95.0, disk_growth=3.0, ram_pct=95.0),
            "services": {"ssh.service": {"active_state": "failed"}},
            "paths": {"/etc/evil": {"size_bytes": 999_999_999, "exists": True}},
            "processes": {"nginx.service": {"pid": 999, "ram_rise_pct": 40.0}},
            "backups": {"/etc/passwd": {"exists": True, "checksum_matches": True}},
        }
    )

    for fault in FaultType:
        matched = match_fault(fault, out_of_policy_ev, policy, tracker)
        assert matched.target is None
