"""Deterministic fault-signature matching over EvidenceSource."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from mendro.config.settings import MatcherSettings
from mendro.matcher.folder_history import FolderGrowthTracker
from mendro.matcher.process_history import ProcessMemoryTracker
from mendro.matcher.targets import (
    identify_config_target,
    identify_disk_target,
    identify_memory_target,
    identify_stopped_service,
)
from mendro.models.core import Policy
from mendro.models.enums import FaultType, Operation
from mendro.models.interfaces import EvidenceSource


class FaultMatch(BaseModel):
    """Result of deterministic fault matching."""

    model_config = ConfigDict(frozen=True)

    fault_type: FaultType
    target: str | None = None
    reason: str = ""
    evidence_used: list[str] = Field(default_factory=list)


def _scope_roots(policy: Policy, operation: Operation) -> list[str]:
    spec = policy.actions.get(operation)
    return list(spec.scope_roots) if spec is not None else []


def _default_config_paths(policy: Policy, config_paths: list[str] | None) -> list[str]:
    if config_paths is not None:
        return config_paths
    roots = _scope_roots(policy, Operation.ROLLBACK_CONFIG)
    return [f"{root.rstrip('/')}/settings.yaml" for root in roots]


def match_fault(
    fault_type: FaultType,
    evidence: EvidenceSource,
    policy: Policy,
    tracker: FolderGrowthTracker,
    mem_tracker: ProcessMemoryTracker | None = None,
    config_paths: list[str] | None = None,
    settings: MatcherSettings | None = None,
) -> FaultMatch:
    """Match *fault_type* (or infer from evidence if UNKNOWN) to a FaultMatch with target."""
    cfg = settings if settings is not None else MatcherSettings()
    proc_tracker = mem_tracker if mem_tracker is not None else ProcessMemoryTracker()

    if fault_type == FaultType.DISK_TEMP_FILES:
        roots = _scope_roots(policy, Operation.CLEAR_TEMP)
        target, rate = identify_disk_target(
            evidence,
            roots,
            tracker,
            min_disk_growth_pct_per_min=cfg.disk_temp_growth_pct_per_min,
            min_folder_growth_bytes_per_min=cfg.folder_growth_min_bytes_per_min,
        )
        return FaultMatch(
            fault_type=FaultType.DISK_TEMP_FILES,
            target=target,
            reason=f"temp folder target={target}, growth={rate}",
            evidence_used=["path_info", "metrics"],
        )

    if fault_type == FaultType.DISK_LOGS:
        roots = _scope_roots(policy, Operation.ROTATE_LOGS)
        target, rate = identify_disk_target(
            evidence,
            roots,
            tracker,
            min_disk_growth_pct_per_min=cfg.disk_logs_growth_pct_per_min,
            min_folder_growth_bytes_per_min=cfg.folder_growth_min_bytes_per_min,
        )
        return FaultMatch(
            fault_type=FaultType.DISK_LOGS,
            target=target,
            reason=f"logs folder target={target}, growth={rate}",
            evidence_used=["path_info", "metrics"],
        )

    if fault_type == FaultType.MEMORY_LEAK:
        target = identify_memory_target(
            evidence,
            _scope_roots(policy, Operation.RESTART_APPLICATION),
            proc_tracker,
            min_ram_rise_pct=cfg.memory_leak_ram_rise_pct,
        )
        return FaultMatch(
            fault_type=FaultType.MEMORY_LEAK,
            target=target,
            reason=f"memory leak target={target}",
            evidence_used=["process_info"],
        )

    if fault_type == FaultType.SERVICE_DOWN:
        target = identify_stopped_service(evidence, _scope_roots(policy, Operation.RESTART_SERVICE))
        return FaultMatch(
            fault_type=FaultType.SERVICE_DOWN,
            target=target,
            reason=f"stopped service target={target}",
            evidence_used=["service_state"],
        )

    if fault_type == FaultType.CONFIG_ERROR:
        scope_roots = _scope_roots(policy, Operation.ROLLBACK_CONFIG)
        target = identify_config_target(
            evidence,
            _default_config_paths(policy, config_paths),
            scope_roots=scope_roots,
        )
        return FaultMatch(
            fault_type=FaultType.CONFIG_ERROR,
            target=target,
            reason=f"config rollback target={target}",
            evidence_used=[],
        )

    # UNKNOWN fault_type: infer deterministically from evidence
    svc_target = identify_stopped_service(evidence, _scope_roots(policy, Operation.RESTART_SERVICE))
    if svc_target is not None:
        return FaultMatch(
            fault_type=FaultType.SERVICE_DOWN,
            target=svc_target,
            reason=f"inferred stopped service target={svc_target}",
            evidence_used=["service_state"],
        )

    temp_roots = _scope_roots(policy, Operation.CLEAR_TEMP)
    log_roots = _scope_roots(policy, Operation.ROTATE_LOGS)
    min_disk_growth = min(cfg.disk_temp_growth_pct_per_min, cfg.disk_logs_growth_pct_per_min)
    disk_target, rate = identify_disk_target(
        evidence,
        temp_roots + log_roots,
        tracker,
        min_disk_growth_pct_per_min=min_disk_growth,
        min_folder_growth_bytes_per_min=cfg.folder_growth_min_bytes_per_min,
    )
    if disk_target is not None:
        inferred_type = (
            FaultType.DISK_TEMP_FILES if disk_target in temp_roots else FaultType.DISK_LOGS
        )
        return FaultMatch(
            fault_type=inferred_type,
            target=disk_target,
            reason=f"inferred disk fault target={disk_target}, growth={rate}",
            evidence_used=["path_info", "metrics"],
        )

    mem_target = identify_memory_target(
        evidence,
        _scope_roots(policy, Operation.RESTART_APPLICATION),
        proc_tracker,
        min_ram_rise_pct=cfg.memory_leak_ram_rise_pct,
    )
    if mem_target is not None:
        return FaultMatch(
            fault_type=FaultType.MEMORY_LEAK,
            target=mem_target,
            reason=f"inferred memory leak target={mem_target}",
            evidence_used=["process_info"],
        )

    return FaultMatch(
        fault_type=FaultType.UNKNOWN,
        target=None,
        reason="no deterministic fault signature matched",
        evidence_used=[],
    )
