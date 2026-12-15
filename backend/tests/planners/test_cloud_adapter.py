"""Tests for optional CloudLLMRecorder (default-off, structured allowlist, fallback order)."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mendro.config.settings import LLMSettings
from mendro.evidence.fake import FakeEvidence
from mendro.models.clock import FakeClock
from mendro.models.core import ActionSpec, FixPlan, Policy
from mendro.models.enums import FaultType, Operation, PlanSource, Risk
from mendro.planners.chain import PlannerChain
from mendro.planners.cloud_adapter import CloudLLMRecorder, CloudTransport
from mendro.planners.llm_recorder import GatedLLMPlanner, LLMGenerationResult, LocalLLMRecorder
from mendro.planners.recording import PlanRecorderWriter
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
        },
        thresholds={"disk_pct": 90.0},
    )


def _evidence() -> FakeEvidence:
    return FakeEvidence(
        {
            "metrics": {
                "timestamp": 1000.0,
                "cpu_pct": 15.0,
                "ram_pct": 40.0,
                "disk_pct": 94.0,
                "disk_growth_pct_per_min": 0.0,
                "net_kbps": 2.0,
                "during_incident": True,
                "llm_running": False,
                "raw_log": "SECRET_TOKEN=do_not_send",
            }
        }
    )


class _FakeCloudTransport:
    def __init__(self, response_text: str, *, model_name: str = "cloud-model-v1") -> None:
        self.response_text = response_text
        self.model_name = model_name
        self.calls: list[dict[str, Any]] = []

    def complete(self, *, payload: dict[str, Any], max_tokens: int) -> LLMGenerationResult:
        self.calls.append({"payload": payload, "max_tokens": max_tokens})
        return LLMGenerationResult(raw_text=self.response_text, model_name=self.model_name)


def test_cloud_adapter_is_noop_when_disabled_or_offline() -> None:
    transport = _FakeCloudTransport(
        json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"})
    )
    assert isinstance(transport, CloudTransport)

    disabled = CloudLLMRecorder(
        settings=LLMSettings(cloud_enabled=False),
        policy=_policy(),
        transport=transport,
        is_online=lambda: True,
    )
    assert disabled.plan(FaultType.UNKNOWN, _evidence()) is None
    assert transport.calls == []

    offline = CloudLLMRecorder(
        settings=LLMSettings(cloud_enabled=True),
        policy=_policy(),
        transport=transport,
        is_online=lambda: False,
    )
    assert offline.plan(FaultType.UNKNOWN, _evidence()) is None
    assert transport.calls == []


def test_cloud_adapter_sends_only_structured_allowlist_and_records(tmp_path: Path) -> None:
    transport = _FakeCloudTransport(
        json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp", "source": "rule"})
    )
    out_file = tmp_path / "cloud.jsonl"
    writer = PlanRecorderWriter(clock=FakeClock(1700000500.0))

    cloud = CloudLLMRecorder(
        settings=LLMSettings(cloud_enabled=True),
        policy=_policy(),
        transport=transport,
        is_online=lambda: True,
        writer=writer,
        output_path=out_file,
    )
    plan = cloud.plan(FaultType.UNKNOWN, _evidence())
    assert isinstance(plan, FixPlan)
    assert plan.source == PlanSource.LLM
    assert plan.fault_type == FaultType.UNKNOWN

    assert len(transport.calls) == 1
    sent = transport.calls[0]["payload"]
    assert set(sent.keys()) == {
        "fault_type",
        "numeric_metrics",
        "scope_roots",
        "allowed_operations",
    }
    assert "SECRET_TOKEN" not in json.dumps(sent)

    record = json.loads(out_file.read_text(encoding="utf-8").strip())
    assert record["backend"] == "cloud"
    assert record["origin"] == "recorded"
    assert record["model_name"] == "cloud-model-v1"


@dataclass
class _LowRamProbe:
    def free_ram_mb(self) -> float:
        return 512.0

    def free_disk_mb(self) -> float:
        return 16384.0


class _UnusedLocalTransport:
    def generate(
        self,
        *,
        prompt: str,
        json_schema: dict[str, Any],
        model_tag: str,
        max_tokens: int,
        keep_alive: int | str,
    ) -> LLMGenerationResult:
        raise AssertionError("Local transport should not be called when gate blocks")


def test_planner_chain_falls_back_to_cloud_only_when_local_skips() -> None:
    cloud_transport = _FakeCloudTransport(
        json.dumps({"operation": "clear_temp", "target": "/sandbox/app/tmp"})
    )
    gated_local = GatedLLMPlanner(
        gate=ResourceGate(settings=LLMSettings(), probe=_LowRamProbe()),
        recorder=LocalLLMRecorder(
            settings=LLMSettings(),
            policy=_policy(),
            transport=_UnusedLocalTransport(),
        ),
    )
    cloud = CloudLLMRecorder(
        settings=LLMSettings(cloud_enabled=True),
        policy=_policy(),
        transport=cloud_transport,
        is_online=lambda: True,
    )
    chain = PlannerChain([RuleTablePlanner(_policy()), gated_local, cloud])
    plan = chain.plan(FaultType.UNKNOWN, _evidence())
    assert plan is not None
    assert plan.operation == Operation.CLEAR_TEMP
    assert len(cloud_transport.calls) == 1
