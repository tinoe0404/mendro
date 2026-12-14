from mendro.config.loader import load_policy
from mendro.evidence.fake import FakeEvidence
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.models.clock import FakeClock
from mendro.models.enums import FaultType, Operation, PlanSource
from mendro.models.interfaces import Planner
from mendro.planners.rule_table import RuleTablePlanner


def _full_evidence() -> FakeEvidence:
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 25.0,
                "ram_pct": 40.0,
                "disk_pct": 92.0,
                "disk_growth_pct_per_min": 1.5,
                "net_kbps": 1.0,
                "during_incident": True,
                "llm_running": False,
            },
            "paths": {
                "/sandbox/app/tmp": {"size_bytes": 400_000_000, "exists": True},
                "/sandbox/app/logs": {"size_bytes": 100_000_000, "exists": True},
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


def test_rule_table_planner_implements_interface_and_plans_all_five_faults() -> None:
    policy = load_policy()
    planner = RuleTablePlanner(policy=policy, tracker=FolderGrowthTracker(clock=FakeClock(1000.0)))
    assert isinstance(planner, Planner)

    evidence = _full_evidence()
    expected = [
        (FaultType.DISK_TEMP_FILES, Operation.CLEAR_TEMP, "/sandbox/app/tmp"),
        (FaultType.DISK_LOGS, Operation.ROTATE_LOGS, "/sandbox/app/logs"),
        (FaultType.MEMORY_LEAK, Operation.RESTART_APPLICATION, "shopapp.service"),
        (FaultType.SERVICE_DOWN, Operation.RESTART_SERVICE, "postgresql.service"),
        (FaultType.CONFIG_ERROR, Operation.ROLLBACK_CONFIG, "/sandbox/app/config/settings.yaml"),
    ]
    for fault_type, expected_op, expected_target in expected:
        plan = planner.plan(fault_type, evidence)
        assert plan is not None
        assert plan.operation == expected_op
        assert plan.target == expected_target
        assert plan.fault_type == fault_type
        assert plan.source == PlanSource.RULE
        assert plan.attempt == 1


def test_rule_table_planner_returns_none_for_unknown_or_missing_target() -> None:
    policy = load_policy()
    planner = RuleTablePlanner(policy=policy, tracker=FolderGrowthTracker(clock=FakeClock(1000.0)))
    empty_evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 10.0,
                "ram_pct": 20.0,
                "disk_pct": 30.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 0.0,
                "during_incident": False,
                "llm_running": False,
            }
        }
    )
    assert planner.plan(FaultType.UNKNOWN, empty_evidence) is None
    assert planner.plan(FaultType.SERVICE_DOWN, empty_evidence) is None
