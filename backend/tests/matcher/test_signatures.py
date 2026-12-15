import pytest

from mendro.config.loader import load_policy
from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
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


def _seed_memory(
    mem_tracker: ProcessMemoryTracker,
    clock: FakeClock,
    service: str = "shopapp.service",
    first_pct: float = 4.0,
    second_pct: float = 15.0,
) -> FakeEvidence:
    ev1 = FakeEvidence(
        {"processes": {service: {"pid": 101, "ram_mb": 200.0, "ram_pct": first_pct}}}
    )
    mem_tracker.sample_from_evidence(service, ev1)
    clock.advance(60.0)
    return FakeEvidence(
        {
            "metrics": _metrics(ram_pct=second_pct),
            "processes": {service: {"pid": 101, "ram_mb": 650.0, "ram_pct": second_pct}},
        }
    )


def test_match_fault_known_types() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    mem_tracker.sample_from_evidence(
        "shopapp.service",
        FakeEvidence(
            {"processes": {"shopapp.service": {"pid": 101, "ram_mb": 200.0, "ram_pct": 4.0}}}
        ),
    )
    clock.advance(60.0)

    evidence = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=92.0, disk_growth=1.5),
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 400_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 10_000_000, "exists": True},
            },
            "processes": {
                "shopapp.service": {"pid": 101, "ram_mb": 650.0, "ram_pct": 16.0, "cpu_pct": 12.0}
            },
            "services": {"postgresql.service": {"active_state": "failed"}},
        }
    )

    m_temp = match_fault(FaultType.DISK_TEMP_FILES, evidence, policy, tracker, mem_tracker)
    assert m_temp.fault_type == FaultType.DISK_TEMP_FILES
    assert m_temp.target == "/sandbox/app/tmp"

    m_logs = match_fault(FaultType.DISK_LOGS, evidence, policy, tracker, mem_tracker)
    assert m_logs.fault_type == FaultType.DISK_LOGS
    assert m_logs.target == "/sandbox/app/logs"

    m_mem = match_fault(FaultType.MEMORY_LEAK, evidence, policy, tracker, mem_tracker)
    assert m_mem.fault_type == FaultType.MEMORY_LEAK
    assert m_mem.target == "shopapp.service"

    m_svc = match_fault(FaultType.SERVICE_DOWN, evidence, policy, tracker, mem_tracker)
    assert m_svc.fault_type == FaultType.SERVICE_DOWN
    assert m_svc.target == "postgresql.service"

    m_cfg = match_fault(FaultType.CONFIG_ERROR, evidence, policy, tracker, mem_tracker)
    assert m_cfg.fault_type == FaultType.CONFIG_ERROR
    assert m_cfg.target == "/sandbox/app/config/settings.yaml"


def test_match_fault_unknown_infers_stopped_service() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence(
        {
            "metrics": _metrics(cpu_pct=50.0),
            "services": {"postgresql.service": {"active_state": "inactive"}},
        }
    )
    matched = match_fault(FaultType.UNKNOWN, evidence, policy, tracker, mem_tracker)
    assert matched.fault_type == FaultType.SERVICE_DOWN
    assert matched.target == "postgresql.service"


def test_match_fault_unknown_stays_unknown_when_nothing_matches() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)
    evidence = FakeEvidence({"metrics": _metrics()})
    matched = match_fault(FaultType.UNKNOWN, evidence, policy, tracker, mem_tracker)
    assert matched.fault_type == FaultType.UNKNOWN
    assert matched.target is None


def test_match_fault_unknown_infers_disk_and_memory_and_explicit_config() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    disk_ev = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=92.0, disk_growth=0.6),
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 400_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 10_000_000, "exists": True},
            },
        }
    )
    m_disk = match_fault(FaultType.UNKNOWN, disk_ev, policy, tracker, mem_tracker)
    assert m_disk.fault_type == FaultType.DISK_TEMP_FILES
    assert m_disk.target == "/sandbox/app/tmp"

    mem_ev = _seed_memory(mem_tracker, clock, "shopapp.service", first_pct=4.0, second_pct=15.0)
    m_mem = match_fault(FaultType.UNKNOWN, mem_ev, policy, tracker, mem_tracker)
    assert m_mem.fault_type == FaultType.MEMORY_LEAK
    assert m_mem.target == "shopapp.service"

    cfg_ev = FakeEvidence({"metrics": _metrics()})
    m_cfg = match_fault(
        FaultType.CONFIG_ERROR,
        cfg_ev,
        policy,
        tracker,
        mem_tracker,
        config_paths=["/sandbox/app/config/custom.yaml"],
    )
    assert m_cfg.target == "/sandbox/app/config/custom.yaml"

    with pytest.raises(ValueError, match="outside policy scope roots"):
        match_fault(
            FaultType.CONFIG_ERROR,
            cfg_ev,
            policy,
            tracker,
            mem_tracker,
            config_paths=["/etc/passwd"],
        )


def test_matcher_never_picks_targets_outside_policy_scope_roots() -> None:
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    out_of_policy_ev = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=95.0, disk_growth=3.0, ram_pct=95.0),
            "services": {"ssh.service": {"active_state": "failed"}},
            "paths": {"/etc/evil": {"size_bytes": 999_999_999, "exists": True}},
            "processes": {"nginx.service": {"pid": 999, "ram_pct": 40.0}},
        }
    )

    # CONFIG_ERROR returns the policy scope-root path directly (without consulting /etc/passwd)
    for fault in FaultType:
        if fault == FaultType.CONFIG_ERROR:
            continue
        matched = match_fault(fault, out_of_policy_ev, policy, tracker, mem_tracker)
        assert matched.target is None


def test_each_fault_queries_only_its_own_operation_scope_roots() -> None:
    """Task B: prove service_down, memory_leak, disk_temp_files, disk_logs only use own roots."""
    policy = load_policy()
    clock = FakeClock(1000.0)
    tracker = FolderGrowthTracker(clock=clock)
    mem_tracker = ProcessMemoryTracker(clock=clock)

    # Seed memory rise on BOTH postgresql.service and shopapp.service
    ev1 = FakeEvidence(
        {
            "processes": {
                "postgresql.service": {"pid": 1, "ram_mb": 100.0, "ram_pct": 4.0},
                "shopapp.service": {"pid": 2, "ram_mb": 100.0, "ram_pct": 4.0},
            }
        }
    )
    mem_tracker.sample_from_evidence("postgresql.service", ev1)
    mem_tracker.sample_from_evidence("shopapp.service", ev1)
    clock.advance(60.0)

    # Cross-contaminated scenario:
    # - shopapp.service is failed (service_down must ignore it, only check postgresql.service)
    # - postgresql.service has +20% RAM rise (memory_leak ignores it, only checks shopapp.service)
    # - /sandbox/app/logs is larger than /sandbox/app/tmp (disk_temp_files must only check tmp,
    #   and disk_logs must only check logs)
    cross_ev = FakeEvidence(
        {
            "metrics": _metrics(disk_pct=92.0, disk_growth=1.0, ram_pct=90.0),
            "services": {
                "shopapp.service": {"active_state": "failed"},
                "postgresql.service": {"active_state": "active"},
            },
            "processes": {
                "postgresql.service": {"pid": 1, "ram_mb": 800.0, "ram_pct": 24.0},
                "shopapp.service": {"pid": 2, "ram_mb": 110.0, "ram_pct": 5.0},
            },
            "paths": {
                "/sandbox/app/logs": {"size_bytes": 500_000_000, "exists": True},
                "/sandbox/app/tmp": {"size_bytes": 10_000_000, "exists": True},
            },
        }
    )

    assert (
        match_fault(FaultType.SERVICE_DOWN, cross_ev, policy, tracker, mem_tracker).target is None
    )
    assert match_fault(FaultType.MEMORY_LEAK, cross_ev, policy, tracker, mem_tracker).target is None
    assert (
        match_fault(FaultType.DISK_TEMP_FILES, cross_ev, policy, tracker, mem_tracker).target
        == "/sandbox/app/tmp"
    )
    assert (
        match_fault(FaultType.DISK_LOGS, cross_ev, policy, tracker, mem_tracker).target
        == "/sandbox/app/logs"
    )
