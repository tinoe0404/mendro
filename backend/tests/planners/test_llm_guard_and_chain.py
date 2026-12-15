"""Tests for llm_running guard, ResourceGate gating, and PlannerChain fallback order."""

import json
from dataclasses import dataclass
from typing import Any

import pytest

from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.core import ActionSpec, FixPlan, Policy
from mendro.models.enums import FaultType, Operation, PlanSource, ReasonCode, Risk
from mendro.planners.chain import PlannerChain
from mendro.planners.llm_flags import LLMFlagProvider
from mendro.planners.llm_recorder import (
    GatedLLMPlanner,
    LLMGenerationResult,
    LLMRecorderError,
    LocalLLMRecorder,
)
from mendro.planners.resource_gate import ResourceGate
from mendro.planners.rule_table import RuleTablePlanner


def _policy() -> Policy:
    return Policy(
        version=1,
        protected_targets=["/sandbox/db/**"],
        actions={
            Operation.CLEAR_TEMP: ActionSpec(
                operation=Operation.CLEAR_TEMP,
                allowed_faults=[FaultType.DISK_TEMP_FILES],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/tmp"],
                recovery_step="restore_from_quarantine",
                recovery_precondition="quarantine_writable",
            ),
            Operation.ROTATE_LOGS: ActionSpec(
                operation=Operation.ROTATE_LOGS,
                allowed_faults=[FaultType.DISK_LOGS],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/logs"],
                recovery_step="restore_from_archive",
                recovery_precondition="archive_space_free",
            ),
            Operation.RESTART_APPLICATION: ActionSpec(
                operation=Operation.RESTART_APPLICATION,
                allowed_faults=[FaultType.MEMORY_LEAK],
                base_risk=Risk.MEDIUM,
                scope_roots=["shopapp.service"],
                recovery_step="restart_previous_state",
                recovery_precondition="unit_known",
            ),
            Operation.RESTART_SERVICE: ActionSpec(
                operation=Operation.RESTART_SERVICE,
                allowed_faults=[FaultType.SERVICE_DOWN],
                base_risk=Risk.MEDIUM,
                scope_roots=["postgresql.service"],
                recovery_step="restart_again_or_report",
                recovery_precondition="unit_known",
            ),
            Operation.ROLLBACK_CONFIG: ActionSpec(
                operation=Operation.ROLLBACK_CONFIG,
                allowed_faults=[FaultType.CONFIG_ERROR],
                base_risk=Risk.LOW,
                scope_roots=["/sandbox/app/config"],
                recovery_step="restore_current_copy",
                recovery_precondition="previous_version_checksum_ok",
            ),
        },
        thresholds={"disk_pct": 90.0, "ram_pct": 90.0, "cpu_pct": 90.0},
    )


@dataclass
class _Probe:
    ram_mb: float = 8192.0
    disk_mb: float = 16384.0

    def free_ram_mb(self) -> float:
        return self.ram_mb

    def free_disk_mb(self) -> float:
        return self.disk_mb


class _ObservingTransport:
    def __init__(
        self, flags: LLMFlagProvider, *, response_text: str | None = None, fail: bool = False
    ) -> None:
        self.flags = flags
        self.response_text = response_text
        self.fail = fail
        self.observed_running_during_call: list[bool] = []
        self.observed_keep_alive: list[int | str] = []

    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        self.observed_running_during_call.append(self.flags.llm_running())
        self.observed_keep_alive.append(keep_alive)
        if self.fail:
            raise LLMRecorderError("simulated transport failure")
        assert self.response_text is not None
        return LLMGenerationResult(raw_text=self.response_text, model_name=model_tag)


def _evidence() -> FakeEvidence:
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 20.0,
                "ram_pct": 50.0,
                "disk_pct": 92.0,
                "disk_growth_pct_per_min": 2.5,
                "net_kbps": 5.0,
                "during_incident": True,
                "llm_running": False,
            },
            "services": {"postgresql.service": {"active_state": "failed", "busy": False}},
        }
    )


def test_llm_running_flag_is_set_during_generate_and_reset_on_return_and_error() -> None:
    flags = LLMFlagProvider()
    ok_transport = _ObservingTransport(
        flags,
        response_text=json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"}),
    )
    recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=_policy(),
        transport=ok_transport,
        flags=flags,
    )

    assert flags.llm_running() is False
    plan = recorder.plan(FaultType.DISK_TEMP_FILES, _evidence())
    assert isinstance(plan, FixPlan)
    assert ok_transport.observed_running_during_call == [True]
    assert ok_transport.observed_keep_alive == [0]
    assert flags.llm_running() is False

    err_transport = _ObservingTransport(flags, fail=True)
    err_recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=_policy(),
        transport=err_transport,
        flags=flags,
    )
    with pytest.raises(LLMRecorderError, match="simulated transport failure"):
        err_recorder.plan(FaultType.DISK_TEMP_FILES, _evidence())
    assert err_transport.observed_running_during_call == [True]
    assert flags.llm_running() is False


def test_gated_llm_planner_skips_when_resources_insufficient() -> None:
    flags = LLMFlagProvider()
    transport = _ObservingTransport(
        flags,
        response_text=json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"}),
    )
    recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=_policy(),
        transport=transport,
        flags=flags,
    )
    gate = ResourceGate(settings=LLMSettings(), probe=_Probe(ram_mb=1024.0))
    gated = GatedLLMPlanner(gate=gate, recorder=recorder)

    assert gated.plan(FaultType.UNKNOWN, _evidence()) is None
    assert gated.last_reason_code == ReasonCode.RESOURCES_INSUFFICIENT
    assert transport.observed_running_during_call == []
    assert flags.llm_running() is False


def test_planner_chain_uses_rule_table_first_and_llm_only_on_unknown() -> None:
    flags = LLMFlagProvider()
    transport = _ObservingTransport(
        flags,
        response_text=json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"}),
    )
    recorder = LocalLLMRecorder(
        settings=LLMSettings(),
        policy=_policy(),
        transport=transport,
        flags=flags,
    )
    gate = ResourceGate(settings=LLMSettings(), probe=_Probe())
    gated = GatedLLMPlanner(gate=gate, recorder=recorder)
    chain = PlannerChain([RuleTablePlanner(_policy()), gated])

    # Known fault hits rule table; LLM is never called.
    known = chain.plan(FaultType.SERVICE_DOWN, _evidence())
    assert known is not None
    assert known.source == PlanSource.RULE
    assert transport.observed_running_during_call == []

    # Unknown fault with no deterministic signature falls back to GatedLLMPlanner.
    unknown_evidence = FakeEvidence(
        {
            "metrics": {
                "timestamp": 1001.0,
                "cpu_pct": 50.0,
                "ram_pct": 50.0,
                "disk_pct": 50.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 5.0,
                "during_incident": True,
                "llm_running": False,
            },
            "services": {"postgresql.service": {"active_state": "active"}},
        }
    )
    unknown = chain.plan(FaultType.UNKNOWN, unknown_evidence)
    assert unknown is not None
    assert unknown.source == PlanSource.LLM
    assert unknown.fault_type == FaultType.UNKNOWN
    assert transport.observed_running_during_call == [True]
    assert flags.llm_running() is False
