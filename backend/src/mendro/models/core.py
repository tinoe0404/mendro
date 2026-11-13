from pydantic import BaseModel, ConfigDict, Field

from mendro.models.enums import (
    CheckStatus,
    FaultType,
    Operation,
    PlanSource,
    ReasonCode,
    Risk,
    Verdict,
)


class Sample(BaseModel):
    model_config = ConfigDict(frozen=True)

    timestamp: float
    cpu_pct: float
    ram_pct: float
    disk_pct: float
    disk_growth_pct_per_min: float
    net_kbps: float
    during_incident: bool
    llm_running: bool


class FixPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation: Operation
    target: str
    parameters: dict[str, str] = Field(default_factory=dict)
    fault_type: FaultType
    source: PlanSource
    attempt: int = 1


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    check_name: str
    status: CheckStatus
    reason_code: ReasonCode
    detail: str
    evidence_used: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True)

    verdict: Verdict
    results: list[CheckResult]
    policy_version: int | str
    decided_at: float


class Approval(BaseModel):
    model_config = ConfigDict(frozen=True)

    plan_hash: str
    resolved_target: str
    policy_version: int | str
    expires_at: float


class ActionSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    operation: Operation
    allowed_faults: list[FaultType]
    base_risk: Risk
    scope_roots: list[str]
    recovery_step: str
    recovery_precondition: str


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True)

    version: int
    sandbox_root: str | None = None
    protected_targets: list[str]
    actions: dict[Operation, ActionSpec]
    thresholds: dict[str, float]
