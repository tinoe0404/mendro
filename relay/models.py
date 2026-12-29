"""Strict Pydantic models for the read-only Mendro relay (Phase T8-9)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HealthState = Literal["healthy", "incident", "attention", "unreachable"]
RelayOutcome = Literal["fixed", "rolled_back", "blocked", "deferred", "cleared"]
FaultTypeStr = Literal[
    "disk_temp_files",
    "disk_logs",
    "memory_leak",
    "service_down",
    "config_error",
    "unknown",
]
OperationStr = Literal[
    "clear_temp",
    "rotate_logs",
    "restart_application",
    "restart_service",
    "rollback_config",
]
VerdictStr = Literal["APPROVE", "BLOCK", "DEFER"]


class SnapshotPayload(BaseModel):
    """Agent-pushed machine status snapshot (no raw telemetry, no customer_id)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    machine_id: str
    name: str
    health: HealthState
    last_seen: float
    open_incidents: int = Field(ge=0)


class AlertPayload(BaseModel):
    """Agent-pushed read-only incident summary (no raw metrics, paths, or customer_id)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    incident_id: str
    machine_id: str
    fault_type: FaultTypeStr
    operation: OperationStr | None = None
    verdict: VerdictStr | None = None
    outcome: RelayOutcome
    opened_at: float
    closed_at: float | None = None
    updated_at: float


class MachineStatusResponse(BaseModel):
    """Machine status shape matching frontend MachineStatus."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    health: HealthState
    last_seen: float
    open_incidents: int
    customer_id: str
    customer_name: str


class RemoteIncidentSummaryResponse(BaseModel):
    """Read-only summary shape matching frontend RemoteIncidentSummary."""

    model_config = ConfigDict(frozen=True)

    id: str
    machine_id: str
    fault_type: FaultTypeStr
    operation: OperationStr | None
    verdict: VerdictStr | None
    outcome: RelayOutcome
    opened_at: float
    closed_at: float | None


class IncidentCountResponse(BaseModel):
    """Weekly count shape matching frontend IncidentCount."""

    model_config = ConfigDict(frozen=True)

    week_start: str
    fault_type: FaultTypeStr
    count: int
    customer_id: str
    machine_id: str
